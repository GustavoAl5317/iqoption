import time
from dotenv import load_dotenv
import os

load_dotenv()

from iqoptionapi.stable_api import IQ_Option

email = os.getenv("IQ_EMAIL")
password = os.getenv("IQ_PASSWORD")

print(f"Conectando como {email}...")
iq = IQ_Option(email, password)
check, reason = iq.connect()

if not check:
    print(f"ERRO ao conectar: {reason}")
    exit(1)

print("Conectado! Aguardando dados...")
time.sleep(3)
iq.update_ACTIVES_OPCODE()
time.sleep(2)

# Metodo 1: get_all_profit (mais confiavel)
print("\n=== ATIVOS VIA get_all_profit ===")
try:
    lucros = iq.get_all_profit()
    for ativo, tipos in sorted(lucros.items()):
        payouts = []
        for tipo, exps in tipos.items():
            for exp, val in exps.items():
                if float(val) > 0:
                    payouts.append(f"{tipo}/{exp}min={int(float(val)*100)}%")
        if payouts:
            print(f"  {ativo}: {', '.join(payouts)}")
except Exception as e:
    print(f"Erro: {e}")

# Metodo 2: get_all_open_time (pode falhar em digital)
print("\n=== ATIVOS VIA get_all_open_time ===")
try:
    todos = iq.get_all_open_time()
    for categoria, ativos in todos.items():
        try:
            abertos = [k for k, v in ativos.items() if isinstance(v, dict) and v.get("open")]
            if abertos:
                print(f"\n[{categoria}] {len(abertos)} abertos: {', '.join(sorted(abertos)[:10])}")
        except Exception:
            pass
except Exception as e:
    print(f"Erro parcial: {e}")

print("\n=== FIM ===")
