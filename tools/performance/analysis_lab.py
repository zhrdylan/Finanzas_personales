"""Aislar ambos cálculos sobre el mismo historial sintético, sin SQL."""

import json
from datetime import date
from decimal import Decimal
from time import perf_counter

from app.modules.analysis import motor


def main():
    rows = [
        {
            "id": month * 50 + i + 1,
            "fecha": motor.restar_meses(date.today(), month),
            "tipo": "gasto" if i % 5 else "ingreso",
            "monto": Decimal(10000 + 137 * i + month),
            "categoria": "Prueba",
            "descripcion": "Prueba",
            "metodo_pago": "efectivo",
        }
        for month in range(12)
        for i in range(50)
    ]
    expenses = [(x["fecha"], x["monto"]) for x in reversed(rows) if x["tipo"] == "gasto"]
    for i in range(6):
        start = perf_counter()
        prediction = motor.calcular_prediccion(expenses)
        middle = perf_counter()
        anomalies = motor.calcular_anomalias(rows)
        end = perf_counter()
        if not prediction.disponible or anomalies.total_analizados != 600:
            raise RuntimeError("El cálculo no procesó el historial esperado.")
        print(
            json.dumps(
                {
                    "run": i,
                    "prediction": round(1000 * (middle - start), 2),
                    "anomalies": round(1000 * (end - middle), 2),
                }
            )
        )


if __name__ == "__main__":
    main()
