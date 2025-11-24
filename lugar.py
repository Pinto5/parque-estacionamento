import socket
import json
import time
import random
import threading
import random

SERVER_HOST = "127.0.0.1" # Obtido pelo terminal com "ipconfig"
SERVER_PORT = 12346
NUM_LUGARES = random.randint(25, 50)
assert 25 <= NUM_LUGARES <= 50
print(f"Número de lugares simulados: {NUM_LUGARES}")

PL = 0.3    # probrabilidade de desocupar lugar
PO = 0.5    # probrabilidade de ocupar lugar
INTERVAL_MIN = 3.0
INTERVAL_MAX = 8.0

lock = threading.Lock()

# Função para enviar mensagens
def send_message(sock, obj):
    sock.sendall((json.dumps(obj) + "\n").encode())
    
# Função que recebe uma resposta e devolve o objeto json
def recv_line(sock):
    buf = bytearray()
    while True:
        b = sock.recv(1)
        if not b:
            raise ConnectionError("Connection closed by server")
        buf += b
        if b == b"\n":
            break
    return json.loads(buf.decode().rstrip("\r\n"))

def run_lugar(thread_idx, lid, initial_occupied):
    try: # ligar ao servidor
        print(f"[client-{thread_idx}] started for lugar {lid} (initial occupied={initial_occupied})")
        occupied = bool(initial_occupied)
        prev = occupied

            # loop de simulação: alterna ocupado/livre e envia STATUS_CHANGE
        while True:
                if not occupied:
                    if random.random() < PO:
                        occupied = True
                else:
                    if random.random() < PL:                            
                        occupied = False

                # apenas envia se houver mudança real de estado
                if occupied != prev:
                    with lock:
                        send_message(s, {"type": "STATUS_CHANGE", "id": lid, "occupied": occupied})
                        reply = recv_line(s)
                    print(f"[server->{thread_idx}]", reply)

                    if reply.get("type") == "ERROR":
                        print(f"[client-{thread_idx}] server error: {reply.get('code')} - {reply.get('message')}")
                    elif reply.get("type") not in  ("OK","CHANGED_STATUS"):
                        print(f"[client-{thread_idx}] unexpected reply (expected OK/CHANGED_STATUS).")
                    prev = occupied
                # espera aleatória só para simular mudanças                
                time.sleep(random.uniform(INTERVAL_MIN,INTERVAL_MAX))

    except KeyboardInterrupt:
            print(f"\n[client-{thread_idx}] stopping (Ctrl+C)")
    except ConnectionError as e:
            print(f"\n[client-{thread_idx}] connection error: {e}")

if __name__ == "__main__":


    try:
        s = socket.create_connection((SERVER_HOST, SERVER_PORT), timeout=10)
        s.settimeout(None)  # bloqueante
        print(f"[client] connected to {SERVER_HOST}:{SERVER_PORT}")

        # esperar a mensagem inicial (CONNECTED)
        msg = recv_line(s)
        print(f"[server]", msg)
        if not isinstance(msg, dict) or msg.get("type") != "CONNECTED":
            print("[client] unexpected first message; continuing anyway")

        # regista N lugares e guarda estados iniciais
        ids = []
        initial_state = {}
        # pedir registo (REGISTER)
        for i in range(NUM_LUGARES):
            with lock:
                send_message(s, {"type": "REGISTER"})
                reply = recv_line(s)
            print(f"[server]", reply)

        # Caso de sucesso: ID_ASSIGNED com campo id
            if reply.get("type") == "ID_ASSIGNED" and "id" in reply:
                lid = reply["id"]
                ids.append(lid)
                initial_state[lid] = bool(reply.get("occupied", False))
                continue

            # Parque cheio: parar de registar lugares neste cliente
            if reply.get("type") == "ERROR" and reply.get("code") == "PARK_FULL":
                print("[client] Park Full: Stopped registering places.")
                break

            # Outro erro qualquer
            print("[client] unexpected reply when registering:", reply)
            break


        # cria threads por lugar
        threads = []
        for i, lid in enumerate(ids, start=1):
            t = threading.Thread(target=run_lugar, args=(i,lid, initial_state[lid]), daemon=True)
            t.start()
            threads.append(t)

        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("A terminar...")
