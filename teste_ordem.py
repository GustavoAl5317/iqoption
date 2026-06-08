import time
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
time.sleep(2)

banca = iq.get_balance()
print(f"Conta: {conta} | Banca: R${banca:.2f}")

# --- Testa ordem turbo ---
valor     = 6
sinal     = "call"
expiracao = 1

# Testa todos os pares ate achar um que funciona
PARES_TESTAR = [
    "EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "NZDUSD",
    "USDCAD", "USDCHF", "EURJPY", "GBPJPY",
    "EURUSD-OTC", "GBPUSD-OTC", "USDJPY-OTC", "AUDUSD-OTC",
]

check_buy = False
order_id  = None
ativo     = None

for par in PARES_TESTAR:
    print(f"Testando {par}... ", end="", flush=True)
    try:
        c, oid = iq.buy(valor, par, sinal, expiracao)
        if c:
            print(f"FUNCIONOU! order_id={oid}")
            check_buy = True
            order_id  = oid
            ativo     = par
            break
        else:
            print(f"recusado")
    except Exception as e:
        print(f"erro: {e}")

if check_buy:
    print(f"Ordem entrou! Aguardando resultado ({expiracao} min)...")
    banca_depois = iq.get_balance()
    print(f"Banca apos entrada: R${banca_depois:.2f} (deduziu R${banca - banca_depois:.2f})")

    # Aguarda resultado
    for i in range(int(expiracao * 60) + 30):
        win = iq.check_win_v3(order_id)
        if win is not None:
            if win > 0:
                print(f"GANHOU R${win:.2f}!")
            else:
                print(f"PERDEU R${abs(win):.2f}")
            break
        time.sleep(1)
        if i % 10 == 0:
            print(f"  aguardando... {i}s")
else:
    print("Turbo falhou. Tentando DIGITAL...")
    try:
        check_dig, order_id2 = iq.buy_digital_spot(ativo, valor, sinal, expiracao)
        print(f"Digital: check={check_dig} | order_id={order_id2}")
    except Exception as e:
        print(f"ERRO digital: {e}")
