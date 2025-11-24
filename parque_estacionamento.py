
import socket
import time
import threading
import json
import csv
from pathlib import Path
from flask import Flask, jsonify, request
from flask_cors import CORS
from datetime import datetime, date, timezone
import requests

# Configuração básica do parque/servidor
port = 12346
REST_PORT = 5727

nomeParque = "Braga Parque"
CAPACIDADE = 50
assert CAPACIDADE >= 25 # garante a capacidade mínima exigida
latitude = 41.5416469
longitude = -8.4188962
tarifaBase = 1.5
tarifaHora = 0.5
tarifaMaxima = 10
tempoTarifa = 3600 # tempo da tarifa por hora
ATUALIZAR_3M = 150 # tempo para atualizar registo parque

GESTOR_URL = "http://192.168.233.151:8080/parque"

free_ids=list(range(CAPACIDADE,0,-1)) # caso pretenda apagar o terminal lugar e voltar a correr 
lugares = {}
lock = threading.Lock() # protege acessos concorrentes a lugares
file_lock = threading.Lock()

BASE_DIR = Path(__file__).parent.resolve()
DATA_DIR = BASE_DIR / ("data")
SESSOES_CSV = DATA_DIR / "sessoes.csv"
EVENTS_JSONL = DATA_DIR / "events.jsonl"

# Tipos de mensagens enviadas do cliente
REQUIRED_FIELDS = {
    "REGISTER": [],
    "STATUS_CHANGE": ["id", "occupied"]
}

def init_files():
    DATA_DIR.mkdir(parents=True, exist_ok=True) # assim não falha caso existir
    if not SESSOES_CSV.exists():
        with SESSOES_CSV.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow([
                "timestamp", "lugar_id", "started_at", "ended_at", "duration_sec",
                "duration_min", "price", "currency"
            ])
    if not EVENTS_JSONL.exists():
        EVENTS_JSONL.touch()
# Regista uma sessão concluída em CSV
def log_session_csv(lugar_id: int, started_at: float, ended_at: float, duration_sec: float,
                    price: float, currency: str = "EUR"):
    row = [
        time.time(),
        lugar_id,
        started_at,
        ended_at,
        duration_sec,
        duration_sec / 60.0,
        round(price, 2),
        currency
    ]
    with file_lock:
        with SESSOES_CSV.open("a", newline= "", encoding="utf-8", buffering= 1) as f:
            csv.writer(f).writerow(row)

# Regista eventos operacionais em JSON
def log_event_jsonl(event_obj: dict):
    rec = dict(event_obj)
    rec["logged_at"] = time.time()
    with file_lock:
        with EVENTS_JSONL.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

       
            


# Função para enviar mensagens
def send_message(c,obj):
    data = (json.dumps(obj) + "\n").encode()
    c.sendall(data)


# Função que recebe uma resposta e devolve o objeto json
def recv_line(c):
    buffer = bytearray()
    while True:
        chunk = c.recv(1)
        if not chunk:
            raise ConnectionError("Conection closed from the server.")
        buffer+=chunk
        if chunk == b"\n":
            break
    return json.loads(buffer.decode().rstrip("\n"))


# Função que valida as mensagens recebidas e os seus tipos
def validate_message(msg: dict) -> str:

    if not isinstance(msg, dict):
        raise ValueError("JSON message is not an object (dict)")

    t = msg.get("type")
    if not isinstance(t, str):
        raise ValueError("Missing or non-string 'type' field")

    if t not in REQUIRED_FIELDS:
        raise ValueError(f"Unknown type: {t}")

    for field in REQUIRED_FIELDS[t]:
        if field not in msg:
            raise ValueError(f"Missing required field '{field}' for type {t}")

    if t == "STATUS_CHANGE":
        if not isinstance(msg["id"], int):
            raise ValueError("Field 'id' must be an int")
        if not isinstance(msg["occupied"], bool):
            raise ValueError("Field 'occupied' must be a bool")

    return t



# funcao que cria um novo lugar
def register_lugar():
    with lock:
        if not free_ids:
            raise RuntimeError("Park is full")
        lid = free_ids.pop()
        lugar = {"id": lid, "occupied": False, "start_time": None}
        lugares[lid] = lugar
        return lugar
    
def unregister_lugar(lid: int):
    with lock:
        lugares.pop(lid, None)
        if lid not in free_ids:
            free_ids.append(lid)  # devolve o ID à pool
        log_event_jsonl({"type": "UNREGISTER", "id": lid})
    
# Calcula preço dado a duração
def compute_price(secounds: float) -> float:
    if secounds<=0:
        return 0.0
    extra_secounds = max(0.0, secounds - tempoTarifa)
    extra_value = extra_secounds * (tarifaHora / tempoTarifa)
    price = tarifaBase + extra_value
    return float(min(price, tarifaMaxima))


def send_error(c, code, message):
    send_message(c, {"type": "ERROR", "code": code, "message": message})


# Se o lugar estiver ocupado, faz checkout imediato
def force_checkout(lugar_id: int, reason: str = "connection_closed"):

    now = time.time()
    with lock:
        ref = lugares.get(lugar_id)
        if ref is None:
            # lugar removido/inesperado
            log_event_jsonl({"type": "AUTO_CHECKOUT_SKIP", "id": lugar_id, "reason": "unknown_id"})
            return

        if not ref.get("occupied", False):
            log_event_jsonl({"type": "AUTO_CHECKOUT_SKIP", "id": lugar_id, "reason": "already_free"})
            return

        started_at = ref.get("start_time")
        ref["occupied"] = False
        ref["start_time"] = None

    if started_at is None:
        log_event_jsonl({"type": "AUTO_CHECKOUT_ERROR", "id": lugar_id, "reason": "no_active_session"})
        return

    duration_sec = max(0.0, now - started_at)
    amount = compute_price(duration_sec)

    log_session_csv(
        lugar_id=lugar_id,
        started_at=started_at,
        ended_at=now,
        duration_sec=duration_sec,
        price=amount,
        currency="EUR"
    )

    log_event_jsonl({
        "type": "AUTO_CHECKOUT",
        "id": lugar_id,
        "started_at": started_at,
        "ended_at": now,
        "duration_sec": duration_sec,
        "price": round(amount, 2),
        "currency": "EUR",
        "reason": reason
    })

# PARQUE DE ESTACIONAMENTO

app = Flask(__name__)
CORS(app)
@app.route("/info", methods = ["GET"])
def regist_parque():
    if(request.method=="GET"):
        ocup = 0
        for lugar in lugares.values():
            if lugar["occupied"]:
                ocup+=1
        free = CAPACIDADE - ocup
        
        return jsonify({
            "nome": nomeParque, 
            "lotação": CAPACIDADE, 
            "livre": free,
            "tarifa_base": tarifaBase,
            "tarifa/h": tarifaHora,
            "tarifa_max": tarifaMaxima,
            "latitude": latitude,
            "longitude": longitude}), 200
    
@app.route("/custo", methods = ["GET"])
def simular_estadia():
    tempo = request.args.get("tempo")
    if tempo is None:
        return jsonify({"erro": "Parâmetro *tempo* em falta"}), 400
    try:
        minutos = float(tempo)
    except ValueError:
        return jsonify({"erro": "Parâmetro *tempo* inválido"}), 400
    if minutos < 0:
        return jsonify({"erro": "Parâmetro *tempo* não pode ser negativo"}), 400
    
    segundos = minutos * 60.0
    valor = compute_price(segundos)

    return jsonify({"valor": round(valor,2)}), 200

# Lê o csv de sessoes
def read_sessions_csv():
    with file_lock:
        if not SESSOES_CSV.exists():
            return []
    with SESSOES_CSV.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))

# Soma as sessoes de hoje e calcula o lucro do dia
def today_stats_from_csv():
    rows = read_sessions_csv()
    today = date.today()
    sessions_today = 0
    revenue_today = 0.0

    for r in rows:
        try:
            ts = float(r.get("timestamp", 0))
            dt = datetime.fromtimestamp(ts)
            if dt.date() == today:
                sessions_today += 1
                revenue_today += float(r.get("price", 0.0))
        except Exception:
            continue
    return sessions_today, round(revenue_today,2)


@app.route("/stats", methods=["GET"])
def stats():
    ocup = sum(bool(lugar.get("occupied")) for lugar in lugares.values())
    livre = CAPACIDADE - ocup
    utilization = (ocup / CAPACIDADE) if CAPACIDADE else 0.0
    sessions_today, revenue_today = today_stats_from_csv()
    return jsonify({
        "name": nomeParque,
        "capacity": CAPACIDADE,
        "occupied": ocup,
        "free": livre,
        "utilization": round(utilization, 3),
        "sessions_today": sessions_today,
        "revenue_today": revenue_today,
        "currency": "EUR"
    }), 200
# GESTOR DE PARQUES

# Necessário para descobrir o ip deste pc
def get_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.168.233.151", 8080))
        return s.getsockname()[0]
    finally:
        s.close()

def register_gestor():
    content = {
        "nome" : nomeParque,
        "ip" : get_ip(),
        "porta" : REST_PORT
    }
    try:
        r = requests.post(GESTOR_URL, json=content, timeout= 5)
        r.raise_for_status()
        log_event_jsonl({"type": "GESTOR_REGISTER_OK", "status": r.status_code, "content": content})
    except requests.Timeout as e:
        log_event_jsonl({"type": "GESTOR_REGISTER_FAIL", "reason": "timeout", "error": str(e)})
    except requests.ConnectionError as e:
        log_event_jsonl({"type": "GESTOR_REGISTER_FAIL", "reason": "connection_error", "error": str(e)})

def loop_register():
    while True:
        register_gestor()
        time.sleep(ATUALIZAR_3M)


# trata uma ligação de um "lugar" (cliente)
def handle_lugar(c, addr) :
    ip, remote_port = addr
    assigned_ids = set()
    print(f"Got a connection with a parking space from: {ip}:{remote_port}.")
    log_event_jsonl({"type": "NEW_CONNECTION", "ip": ip, "port": remote_port})
    try:
        send_message(c, {"type": "CONNECTED", "park": nomeParque, "latitude" : latitude, "longitude": longitude})

        while True:
            try:
                msg = recv_line(c)
                t = validate_message(msg)
            except json.JSONDecodeError as e:
                send_error(c, "BAD_JSON", str(e))
                continue
            except ValueError as e:
                send_error(c, "BAD_MESSAGE", str(e))
                continue
            except ConnectionError:
                break
            if t == "REGISTER":
                try:
                    lugar = register_lugar()
                    assigned_ids.add(lugar["id"])

                    send_message(c, {"type": "ID_ASSIGNED", "id" : lugar["id"], "occupied" : lugar["occupied"], "started_at" : lugar["start_time"]})
                    log_event_jsonl({"type" : "REGISTER", "id": lugar["id"]})
                except RuntimeError as e:
                    send_error(c, "PARK_FULL", str(e))
                    continue
            
            elif t == "STATUS_CHANGE":
                lugar_id = msg["id"]
                new_occupied = msg["occupied"]
                now = time.time()
                with lock:
                    ref = lugares.get(lugar_id)
                    if ref is None:
                        send_error(c, "UNKNOWN_ID", f"id {lugar_id} not found")
                        continue
                    if lugar_id not in assigned_ids:
                        send_error(c, "FORBIDDEN", "id does not belong to this connection")
                        continue 

                    # transição de livre para ocupado
                    old_occupied = ref["occupied"]
                    if new_occupied and not old_occupied:
                        ref["occupied"] = True
                        ref["start_time"] = now
                        send_message(c, {"type":"CHANGED_STATUS", "id": lugar_id, "occupied" : True, "started_at": now})
                        log_event_jsonl({"type": "OCCUPIED", "id": lugar_id, "started_at": now})
                    # transição de ocupado para livre
                    elif not new_occupied and old_occupied:
                        ref["occupied"] = False
                        started_at = ref.get("start_time")
                        ref["start_time"] = None

                        if started_at is None:
                            send_error(c, "NO_ACTIVE_SESSION", f"id {lugar_id} had no active session")
                            continue

                        duration_sec = max(0.0, now - started_at)
                        amount = compute_price(duration_sec)

                        log_session_csv(
                            lugar_id=lugar_id,
                            started_at=started_at,
                            ended_at=now,
                            duration_sec=duration_sec,
                            price=amount,
                            currency="EUR"
                        )

                        log_event_jsonl({
                            "type": "CHECKOUT",
                            "id": lugar_id,
                            "started_at": started_at,
                            "ended_at": now,
                            "duration_sec": duration_sec,
                            "price": round(amount, 2),
                            "currency": "EUR"
                        })

                        send_message(c, {
                            "type" : "CHANGED_STATUS",
                            "id" : lugar_id,
                            "occupied" : False,
                            "started_at" : started_at,
                            "ended_at" : now,
                            "duration_sec" : duration_sec,
                            "duration_min" : duration_sec / 60.0,
                            "price" : round(amount, 2),
                            "currency" : "EUR"
                        })

                    # caso o estado não tenha mudado    
                    else:
                        payload = {"type": "CHANGED_STATUS", "id" : lugar_id, "occupied" : ref["occupied"]}
                        if ref["occupied"] and ref.get("start_time") is not None:
                            payload["started_at"] = ref["start_time"]
                        send_message(c, payload)
                        log_event_jsonl({"type": "SAME_STATUS", "id": lugar_id, "occupied": ref["occupied"]})

    finally:
        ids_sorted = sorted(assigned_ids)
        for lid in ids_sorted:
            force_checkout(lid, reason="connection_closed")
            unregister_lugar(lid)

        c.close()
        log_event_jsonl({"type": "CONNECTION_CLOSED", "ip": ip, "port": remote_port, "ids": ids_sorted})


def run_api_rest():
    app.run(host="0.0.0.0", port = REST_PORT, debug=False, use_reloader=False)

init_files()     
threading.Thread(target=loop_register, daemon=True).start()
threading.Thread(target=run_api_rest, daemon=True).start()
s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("0.0.0.0", port))
print("Socket bound to %s." %(port))
s.listen(CAPACIDADE)
print("Server is listening...")

while True:
    c, addr = s.accept()
    threading.Thread(target = handle_lugar, args=(c, addr), daemon=True).start()
