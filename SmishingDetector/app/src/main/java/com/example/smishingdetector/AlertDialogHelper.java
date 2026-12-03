package com.example.smishingdetector;

import android.app.AlertDialog;
import android.content.Context;
import android.graphics.Color;
import android.graphics.Typeface;
import android.view.Gravity;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONObject;

public class AlertDialogHelper {

    public static void mostrarResultadoAlerta(Context context, JSONObject resultado) {
        try {
            String nivel = resultado.optString("nivel_riesgo", "SEGURO");

            String etiquetaDiagnostico;
            int colorSemaforo;

            if ("ALTO_RIESGO".equals(nivel)) {
                etiquetaDiagnostico = "Smishing";
                colorSemaforo = Color.parseColor("#D32F2F"); // Rojo
            } else if ("SOSPECHOSO".equals(nivel)) {
                etiquetaDiagnostico = "Probable Smishing";
                colorSemaforo = Color.parseColor("#F57C00"); // Naranja
            } else {
                etiquetaDiagnostico = "No es Smishing";
                colorSemaforo = Color.parseColor("#388E3C"); // Verde
            }

            LinearLayout layout = new LinearLayout(context);
            layout.setOrientation(LinearLayout.VERTICAL);
            layout.setPadding(50, 50, 50, 30);

            TextView tvBadge = new TextView(context);
            tvBadge.setText(etiquetaDiagnostico);
            tvBadge.setTextSize(22f);
            tvBadge.setTypeface(null, Typeface.BOLD);
            tvBadge.setGravity(Gravity.CENTER);
            tvBadge.setPadding(24, 36, 24, 36);
            tvBadge.setTextColor(Color.WHITE);
            tvBadge.setBackgroundColor(colorSemaforo);

            layout.addView(tvBadge);

            new AlertDialog.Builder(context)
                    .setView(layout)
                    .setPositiveButton("Aceptar", null)
                    .show();

        } catch (Exception e) {
            e.printStackTrace();
        }
    }
}