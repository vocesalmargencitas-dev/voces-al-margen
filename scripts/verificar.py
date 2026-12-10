"""Verifica palabra por palabra las citas pendientes contra su fuente digitalizada.

Uso:
  python scripts/verificar.py            # verifica las citas en estado «pendiente»
  python scripts/verificar.py --todas    # vuelve a verificar también las ya verificadas
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import RAIZ, cargar_citas, guardar_citas, ahora_iso, verificar_cita  # noqa: E402
from validar import errores_de_cita, cargar_config  # noqa: E402
from tarjeta import escribir_faltan  # noqa: E402


def main():
    todas = "--todas" in sys.argv
    config = cargar_config()
    citas = cargar_citas()
    filas = []
    for cita in citas:
        if cita["estado"] == "pendiente" or (todas and cita["estado"] == "verificada"):
            problemas = errores_de_cita(cita, config)
            if problemas:
                cita["estado"] = "rechazada"
                cita["verificacion"] = {"ok": False, "fecha": ahora_iso(), "errores": problemas}
            else:
                cita["verificacion"] = verificar_cita(cita)
                cita["estado"] = "verificada" if cita["verificacion"]["ok"] else "rechazada"
                if cita["estado"] == "verificada":
                    cita.setdefault("en_cola_desde", cita["verificacion"]["fecha"])
            v = cita["verificacion"]
            detalle = v.get("contexto") if v["ok"] else "; ".join(v.get("errores", []))
            filas.append(f"| {cita['id']} | {cita['estado']} | {detalle.replace('|', '/')} |")
            print(f"{cita['estado']:>10}  {cita['id']}")
    guardar_citas(citas)

    cuenta = {e: sum(1 for c in citas if c["estado"] == e) for e in ("pendiente", "verificada", "rechazada", "publicada")}
    informe = [
        "# Informe de verificación", "",
        f"Última ejecución: {ahora_iso()}", "",
        "En cola: " + ", ".join(f"{k}: {v}" for k, v in cuenta.items()), "",
        "| id | resultado | contexto encontrado en la fuente / motivo |",
        "|---|---|---|",
        *(filas or ["| — | — | No había citas que verificar |"]),
        "",
    ]
    ruta = RAIZ / "informes" / "verificacion.md"
    ruta.parent.mkdir(exist_ok=True)
    ruta.write_text("\n".join(informe), encoding="utf-8")
    escribir_faltan(citas)


if __name__ == "__main__":
    main()
