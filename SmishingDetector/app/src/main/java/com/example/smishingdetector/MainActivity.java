package com.example.smishingdetector;

import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.widget.Button;
import android.widget.EditText;
import android.widget.Toast;

import androidx.activity.EdgeToEdge;
import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;
import androidx.appcompat.app.AppCompatActivity;
import androidx.core.content.IntentCompat;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowInsetsCompat;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import com.google.mlkit.vision.common.InputImage;
import com.google.mlkit.vision.text.TextRecognition;
import com.google.mlkit.vision.text.TextRecognizer;
import com.google.mlkit.vision.text.latin.TextRecognizerOptions;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;

public class MainActivity extends AppCompatActivity {

    private EditText etMensajeInput;
    private String rutaAssetsLocal;

    private final ActivityResultLauncher<String> selectorImagenLauncher =
            registerForActivityResult(new ActivityResultContracts.GetContent(), uri -> {
                if (uri != null) {
                    procesarCapturaConOCR(uri);
                }
            });

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        EdgeToEdge.enable(this);
        setContentView(R.layout.activity_main);

        ViewCompat.setOnApplyWindowInsetsListener(findViewById(R.id.main), (v, insets) -> {
            Insets systemBars = insets.getInsets(WindowInsetsCompat.Type.systemBars());
            v.setPadding(systemBars.left + 40, systemBars.top + 32, systemBars.right + 40, systemBars.bottom + 32);
            return insets;
        });

        if (!Python.isStarted()) {
            Python.start(new AndroidPlatform(this));
        }

        rutaAssetsLocal = copiarAssetsAAlmacenamientoInterno();

        etMensajeInput = findViewById(R.id.etMensajeInput);
        Button btnAnalizarTexto = findViewById(R.id.btnAnalizarTexto);
        Button btnSeleccionarCaptura = findViewById(R.id.btnSeleccionarCaptura);

        btnAnalizarTexto.setOnClickListener(v -> {
            String texto = etMensajeInput.getText().toString().trim();
            if (texto.isEmpty()) {
                Toast.makeText(this, "Ingresa o pega un mensaje", Toast.LENGTH_SHORT).show();
                return;
            }
            ejecutarMotorPython("texto", texto, "");
        });

        btnSeleccionarCaptura.setOnClickListener(v -> selectorImagenLauncher.launch("image/*"));
        Button btnLimpiar = findViewById(R.id.btnLimpiar);
        btnLimpiar.setOnClickListener(v -> {
            etMensajeInput.setText("");
            etMensajeInput.requestFocus();
        });
        manejarIntentCompartido(getIntent());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        manejarIntentCompartido(intent);
    }

    private void manejarIntentCompartido(Intent intent) {
        if (intent == null) return;
        String action = intent.getAction();
        String type = intent.getType();

        if (Intent.ACTION_SEND.equals(action) && type != null) {
            if ("text/plain".equals(type)) {
                String textoCompartido = intent.getStringExtra(Intent.EXTRA_TEXT);
                if (textoCompartido != null) {
                    etMensajeInput.setText(textoCompartido);
                    ejecutarMotorPython("texto", textoCompartido, "");
                }
            } else if (type.startsWith("image/")) {
                Uri imageUri = IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri.class);
                if (imageUri != null) {
                    procesarCapturaConOCR(imageUri);
                }
            }
        }
    }

    private void procesarCapturaConOCR(Uri uri) {
        try {
            File tempFile = new File(getCacheDir(), "captura_chat_temp.png");
            try (InputStream in = getContentResolver().openInputStream(uri);
                 FileOutputStream out = new FileOutputStream(tempFile, false)) {
                if (in == null) return;
                byte[] buffer = new byte[4096];
                int bytesRead;
                while ((bytesRead = in.read(buffer)) != -1) {
                    out.write(buffer, 0, bytesRead);
                }
            }

            InputImage image = InputImage.fromFilePath(this, uri);
            TextRecognizer recognizer = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS);

            recognizer.process(image)
                    .addOnSuccessListener(visionText -> {
                        String textoExtraido = visionText.getText();
                        etMensajeInput.setText(textoExtraido);
                        ejecutarMotorPython("imagen", tempFile.getAbsolutePath(), textoExtraido);
                    })
                    .addOnFailureListener(e ->
                            Toast.makeText(this, "Error en lectura OCR: " + e.getMessage(), Toast.LENGTH_LONG).show()
                    );

        } catch (Exception e) {
            Toast.makeText(this, "Error al procesar la imagen: " + e.getMessage(), Toast.LENGTH_LONG).show();
        }
    }

    private void ejecutarMotorPython(String tipo, String dato, String textoOcr) {
        Toast.makeText(this, "Analizando...", Toast.LENGTH_SHORT).show();
        new Thread(() -> {
            try {
                Python py = Python.getInstance();
                PyObject modulo = py.getModule("detector_hibrido");
                PyObject respuesta = modulo.callAttr("analizar_desde_android", rutaAssetsLocal, tipo, dato, textoOcr);
                JSONObject json = new JSONObject(respuesta.toString());

                runOnUiThread(() -> AlertDialogHelper.mostrarResultadoAlerta(this, json));
            } catch (Exception e) {
                runOnUiThread(() -> Toast.makeText(this, "Error: " + e.getMessage(), Toast.LENGTH_LONG).show());
            }
        }).start();
    }

    private String copiarAssetsAAlmacenamientoInterno() {
        File destinoDir = new File(getFilesDir(), "modelos_smishing");
        if (!destinoDir.exists()) destinoDir.mkdirs();

        copiarArchivoAsset("smishing_model.pkl", new File(destinoDir, "smishing_model.pkl"));
        copiarArchivoAsset("tfidf_vectorizer.pkl", new File(destinoDir, "tfidf_vectorizer.pkl"));

        File logosDestino = new File(destinoDir, "logos_referencia");
        if (!logosDestino.exists()) logosDestino.mkdirs();
        try {
            String[] logos = getAssets().list("logos_referencia");
            if (logos != null) {
                for (String logo : logos) {
                    copiarArchivoAsset("logos_referencia/" + logo, new File(logosDestino, logo));
                }
            }
        } catch (Exception ignored) {}

        return destinoDir.getAbsolutePath();
    }

    private void copiarArchivoAsset(String rutaAsset, File destino) {
        try (InputStream in = getAssets().open(rutaAsset);
             FileOutputStream out = new FileOutputStream(destino, false)) {
            byte[] buf = new byte[4096];
            int len;
            while ((len = in.read(buf)) > 0) out.write(buf, 0, len);
        } catch (Exception ignored) {}
    }
}