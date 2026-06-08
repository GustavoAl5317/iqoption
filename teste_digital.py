"""
Diagnóstico do buy_digital_spot — descobre por que trava.
"""
import time
import threading
from dotenv import load_dotenv
import os

load_dotenv()

from iqoptionapi.stable_api import IQ_Option

email    = os.getenv("IQ_EMAIL")
password = os.getenv("IQ_PASSWORD")
conta    = os.getenv("TIPO_CONTA", "PRACTICE")

print(f"Conectando como {email}...")
iq = IQ_Option(email, password)
check, reason = iq.connect()

if not check:
    print(f"ERRO ao conectar: {reason}")
    exit(1)

print("Conectado!")
iq.change_balance(conta)
time.sleep(3)
iq.update_ACTIVES_OPCODE()
time.sleep(2)

# 1. Tenta inicializar canal digital
print("\n[1] Inicializando canal digital...")
try:
    resultado = iq.get_digital_underlying_list_data()
    print(f"    Canal digital: {type(resultado)} | {str(resultado)[:200]}")
    time.sleep(3)
except Exception as e:
    print(f"    ERRO: {e}")

# 2. Verifica ativos digitais disponíveis
print("\n[2] Verificando ativos digitais disponíveis...")
try:
    underlying = iq.get_digital_underlying_list_data()
    if underlying:
        print(f"    Dados recebidos: {str(underlying)[:500]}")
    else:
        print("    NENHUM dado retornado — canal digital não funcionou")
except Exception as e:
    print(f"    ERRO: {e}")

# 3. Testa buy_digital_spot com timeout manual
PARES_TESTAR = ["EURUSD", "GBPUSD", "USDJPY", "USDCAD"]
EXPIRACOES   = [1, 5]

print("\n[3] Testando buy_digital_spot com timeout de 10s...")
for par in PARES_TESTAR:
    for exp in EXPIRACOES:
        resultado = [None, None]
        erro = [None]

        def _run(p=par, e=exp):
            try:
                resultado[0], resultado[1] = iq.buy_digital_spot(p, 1, "call", e)
            except Exception as ex:
                erro[0] = str(ex)

        t = threading.Thread(target=_run, daemon=True)
        t.start()
        t.join(10)

        if t.is_alive():
            print(f"    {par} exp={exp}min → TIMEOUT (travou após 10s)")
        elif erro[0]:
            print(f"    {par} exp={exp}min → ERRO: {erro[0]}")
        else:
            print(f"    {par} exp={exp}min → check={resultado[0]} | id={resultado[1]}")

print("\nDiagnóstico concluído.")
