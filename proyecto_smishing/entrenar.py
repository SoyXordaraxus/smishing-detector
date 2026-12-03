
import argparse
import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict

import joblib
import numpy as np
from scipy.sparse import hstack
from sklearn.base import clone
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import GridSearchCV, StratifiedGroupKFold, StratifiedKFold
from sklearn.pipeline import FeatureUnion, Pipeline

# Rutas directas en Android Studio
RUTA_PYTHON_ANDROID = r"C:\Users\osval\AndroidStudioProjects\SmishingDetector\app\src\main\python"
RUTA_ASSETS_ANDROID = r"C:\Users\osval\AndroidStudioProjects\SmishingDetector\app\src\main\assets"

if os.path.isdir(RUTA_PYTHON_ANDROID) and RUTA_PYTHON_ANDROID not in sys.path:
    sys.path.insert(0, RUTA_PYTHON_ANDROID)

from detector_hibrido import VERSION_NORMALIZACION, normalizar_texto

NOMBRES_CLASES = ["No es Smishing (0)", "Probable Smishing (1)", "Smishing (2)"]


# ─────────────────────────────────── DATOS ───────────────────────────────────
def cargar_dataset(ruta: str):
    """Lee el CSV (columnas: mensaje, etiqueta), normaliza, deduplica y descarta contradicciones."""
    if not os.path.exists(ruta):
        sys.exit(f"No encuentro el dataset: {ruta}")
    etiquetas_por_texto = defaultdict(set)
    crudos_por_texto = {}
    invalidas = 0
    with open(ruta, "r", encoding="utf-8-sig", newline="") as f:
        lector = csv.DictReader(f)
        if not lector.fieldnames or not {"mensaje", "etiqueta"} <= set(lector.fieldnames):
            sys.exit(f"El CSV necesita las columnas 'mensaje' y 'etiqueta' (tiene: {lector.fieldnames})")
        for fila in lector:
            try:
                etiqueta = int((fila["etiqueta"] or "").strip())
            except ValueError:
                invalidas += 1
                continue
            limpio = normalizar_texto(fila["mensaje"] or "")
            if etiqueta not in (0, 1, 2) or not limpio:
                invalidas += 1
                continue
            etiquetas_por_texto[limpio].add(etiqueta)
            crudos_por_texto.setdefault(limpio, fila["mensaje"])

    textos, etiquetas, crudos, contradictorios = [], [], [], []
    for limpio, ets in etiquetas_por_texto.items():
        if len(ets) > 1:
            contradictorios.append((crudos_por_texto[limpio], sorted(ets)))
            continue
        textos.append(limpio)
        etiquetas.append(next(iter(ets)))
        crudos.append(crudos_por_texto[limpio])

    print(f"Filas inválidas descartadas: {invalidas}")
    print(f"Mensajes únicos tras normalizar: {len(textos)}")
    for clase in (0, 1, 2):
        print(f"  Clase {clase}: {etiquetas.count(clase)} únicos")
    if contradictorios:
        print(f"\n⚠ {len(contradictorios)} mensajes aparecen con etiquetas DISTINTAS y se descartaron. Revísalos:")
        for crudo, ets in contradictorios[:8]:
            print(f"   {ets}  {crudo[:90]!r}")
    for clase in (0, 1, 2):
        if etiquetas.count(clase) < 5:
            sys.exit(f"La clase {clase} tiene menos de 5 ejemplos: no se puede entrenar de forma confiable.")
    return textos, np.array(etiquetas), crudos


def agrupar_casi_duplicados(textos, umbral=0.8):
    """Id de grupo por plantilla (Jaccard de palabras >= umbral) para no filtrar datos entre train/test."""
    conjuntos = [set(re.sub(r"\d+", "0", t).split()) for t in textos]
    if len(textos) > 20000:
        ids = {}
        return np.array([ids.setdefault(frozenset(c), len(ids)) for c in conjuntos])
    indice = defaultdict(list)
    reps, grupos = [], []
    for c in conjuntos:
        candidatos = Counter(g for w in c for g in indice[w])
        asignado = None
        for g, _ in candidatos.most_common(25):
            r = reps[g]
            if len(c & r) / max(1, len(c | r)) >= umbral:
                asignado = g
                break
        if asignado is None:
            asignado = len(reps)
            reps.append(c)
            for w in c:
                indice[w].append(asignado)
        grupos.append(asignado)
    return np.array(grupos)


# ────────────────────────────────── MODELO ───────────────────────────────────
def construir_pipeline():
    union = FeatureUnion([
        ("palabras", TfidfVectorizer(ngram_range=(1, 2), max_features=12000, sublinear_tf=True, min_df=2)),
        ("chars", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), max_features=15000,
                                  sublinear_tf=True, min_df=3)),
    ])
    return Pipeline([("features", union), ("clf", LogisticRegression(C=3.5, max_iter=3000, class_weight="balanced"))])


def mostrar_palabras_clave(pipeline, n=12):
    union = pipeline.named_steps["features"]
    clf = pipeline.named_steps["clf"]
    nombres = []
    for etiqueta, vec in union.transformer_list:
        nombres += [f"{etiqueta[:3]}:{x}" for x in vec.get_feature_names_out()]
    nombres = np.array(nombres)
    print("\nPalabras/trozos que más empujan cada clase (si ves folios o nombres sueltos, el dataset tiene atajos):")
    filas = clf.coef_ if clf.coef_.shape[0] > 1 else np.vstack([-clf.coef_, clf.coef_])
    for i, clase in enumerate(clf.classes_):
        top = np.argsort(filas[i])[::-1][:n]
        print(f"  Clase {clase}: " + ", ".join(nombres[top]))


def main():
    carpeta_script = os.path.dirname(os.path.abspath(__file__))
    dataset_default = os.path.join(carpeta_script, "dataset_smishing.csv")
    salida_default = RUTA_ASSETS_ANDROID if os.path.isdir(os.path.dirname(RUTA_ASSETS_ANDROID)) else carpeta_script

    ap = argparse.ArgumentParser(description="Entrena el detector de smishing")
    ap.add_argument("--dataset", default=dataset_default)
    ap.add_argument("--salida", default=salida_default, help="carpeta donde guardar los .pkl")
    ap.add_argument("--rapido", action="store_true", help="omite la búsqueda de hiperparámetros")
    ap.add_argument("--semilla", type=int, default=42)
    args = ap.parse_args()

    textos, y, crudos = cargar_dataset(args.dataset)
    textos = np.array(textos, dtype=object)
    crudos = np.array(crudos, dtype=object)
    grupos = agrupar_casi_duplicados(list(textos))
    print(f"Plantillas distintas (grupos de casi-duplicados): {len(set(grupos))}")

    grupos_por_clase = [len(set(grupos[y == c])) for c in (0, 1, 2)]
    usar_grupos = min(grupos_por_clase) >= 10
    if usar_grupos:
        sgkf = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=args.semilla)
        idx_train, idx_test = next(sgkf.split(textos, y, grupos))
        usar_grupos = all((y[idx_test] == c).sum() >= 3 for c in (0, 1, 2))
    if not usar_grupos:
        print("⚠ Hay pocas plantillas distintas por clase (%s): se usa un corte estratificado normal." % grupos_por_clase)
        grupos = np.arange(len(textos))
        idx_train, idx_test = next(StratifiedKFold(n_splits=5, shuffle=True, random_state=args.semilla).split(textos, y))
    X_train, X_test, y_train, y_test = textos[idx_train], textos[idx_test], y[idx_train], y[idx_test]
    print(f"Entrenamiento: {len(idx_train)}  ·  Prueba: {len(idx_test)}")

    pipeline = construir_pipeline()
    if args.rapido:
        mejor = pipeline.fit(X_train, y_train)
        mejores_params = {"clf__C": 3.5, "clf__class_weight": "balanced"}
        cv_f1 = None
    else:
        rejilla = {"clf__C": [1.0, 3.5, 10.0, 30.0], "clf__class_weight": ["balanced", None]}
        cv = StratifiedGroupKFold(n_splits=4, shuffle=True, random_state=args.semilla)
        busqueda = GridSearchCV(pipeline, rejilla, scoring="f1_macro", cv=cv, n_jobs=-1, refit=True)
        busqueda.fit(X_train, y_train, groups=grupos[idx_train])
        mejor, mejores_params, cv_f1 = busqueda.best_estimator_, busqueda.best_params_, float(busqueda.best_score_)
        print(f"\nMejores hiperparámetros: {mejores_params}  (F1 macro en validación cruzada: {cv_f1:.4f})")

    pred = mejor.predict(X_test)
    exactitud = accuracy_score(y_test, pred)
    f1m = f1_score(y_test, pred, average="macro")
    print(f"\nExactitud global (prueba): {exactitud:.4f}   ·   F1 macro: {f1m:.4f}")
    print(classification_report(y_test, pred, target_names=NOMBRES_CLASES, digits=3, zero_division=0))
    matriz = confusion_matrix(y_test, pred, labels=[0, 1, 2])
    print("Matriz de confusión (filas = real, columnas = predicho):")
    print("            pred0  pred1  pred2")
    for i, fila in enumerate(matriz):
        print(f"  real {i}   " + "  ".join(f"{v:5d}" for v in fila))
    criticos = int(matriz[2][0])
    print(f"\nFalsos negativos críticos (smishing real clasificado como 'No es Smishing'): {criticos}")

    errores = [(crudos[idx_test[i]], int(y_test[i]), int(pred[i])) for i in range(len(y_test)) if y_test[i] != pred[i]]
    if errores:
        print(f"\nPrimeros errores concretos ({min(10, len(errores))} de {len(errores)}):")
        for crudo, real, p in errores[:10]:
            print(f"  real={real} pred={p}  {str(crudo)[:100]!r}")
    mostrar_palabras_clave(mejor)

    final = clone(mejor)
    final.set_params(**{k: v for k, v in mejores_params.items()})
    final.fit(textos, y)

    union = final.named_steps["features"]
    vec_palabras = dict(union.transformer_list)["palabras"]
    vec_chars = dict(union.transformer_list)["chars"]
    modelo = final.named_steps["clf"]

    os.makedirs(args.salida, exist_ok=True)
    ruta_modelo = os.path.join(args.salida, "smishing_model.pkl")
    ruta_vec = os.path.join(args.salida, "tfidf_vectorizer.pkl")
    joblib.dump(modelo, ruta_modelo)
    joblib.dump({"palabras": vec_palabras, "chars": vec_chars, "version_norm": VERSION_NORMALIZACION}, ruta_vec)

    m2, v2 = joblib.load(ruta_modelo), joblib.load(ruta_vec)
    muestra = list(textos[: min(50, len(textos))])
    esperado = final.predict_proba(muestra)
    obtenido = m2.predict_proba(hstack([v2["palabras"].transform(muestra), v2["chars"].transform(muestra)]))
    assert np.allclose(esperado, obtenido), "Lo guardado NO coincide con el pipeline: no uses estos .pkl"

    metricas = {
        "version_normalizacion": VERSION_NORMALIZACION, "mensajes_unicos": int(len(textos)),
        "por_clase": {str(c): int((y == c).sum()) for c in (0, 1, 2)},
        "hiperparametros": {k: (v if v is not None else "ninguno") for k, v in mejores_params.items()},
        "f1_macro_validacion_cruzada": cv_f1, "exactitud_prueba": round(float(exactitud), 4),
        "f1_macro_prueba": round(float(f1m), 4), "falsos_negativos_criticos": criticos,
        "matriz_confusion": matriz.tolist(),
    }
    with open(os.path.join(args.salida, "smishing_metricas.json"), "w", encoding="utf-8") as f:
        json.dump(metricas, f, ensure_ascii=False, indent=2)
    print(f"\nListo. Guardado directamente en '{args.salida}':")
    print("  - smishing_model.pkl")
    print("  - tfidf_vectorizer.pkl")
    print("  - smishing_metricas.json")


if __name__ == "__main__":
    main()