import socket
import threading
import json

HOST = '127.0.0.1'
PORT = 65432

clients = {}


def broadcast(message):
    try:
        encoded_msg = (json.dumps(message) + '\n').encode('utf-8')
        for client in list(clients.values()):
            try:
                client['conn'].sendall(encoded_msg)
            except:
                pass
    except Exception as e:
        print(f"Błąd: {e}")


def handle_client(conn, addr):
    print(f"{addr} polaczono")
    clients[addr] = {
        "conn": conn,
        "state": {"id": str(addr), "nick": "", "type": "", "x": 0, "y": 0}
    }

    buffer = ""
    try:
        while True:
            data = conn.recv(4096)
            if not data:
                break

            buffer += data.decode('utf-8')
            while '\n' in buffer:
                line, buffer = buffer.split('\n', 1)
                if line.strip():
                    msg = json.loads(line)

                    if msg.get("action") == "POSITION":
                        clients[addr]["state"].update({
                            "x": msg.get("x"),
                            "y": msg.get("y"),
                            "type": msg.get("type"),
                            "nick": msg.get("nick")
                        })

                        all_players = [c["state"] for c in clients.values()]
                        broadcast({"action": "UPDATE_ALL", "players": all_players})

                    elif msg.get("action") == "BOX_POSITION":
                        broadcast({
                            "action": "UPDATE_BOX",
                            "id": msg.get("id"),
                            "x": msg.get("x"),
                            "y": msg.get("y")
                        })

    except Exception as e:
        print(f"BŁAD {addr}: {e}")
    finally:
        print(f"ROZŁĄCZONO {addr}")
        conn.close()
        if addr in clients:
            del clients[addr]

        all_players = [c["state"] for c in clients.values()]
        broadcast({"action": "UPDATE_ALL", "players": all_players})


def start_server():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind((HOST, PORT))
    server.listen()
    print(f"Nasłuchiwanie na {HOST}:{PORT}")

    while True:
        conn, addr = server.accept()
        thread = threading.Thread(target=handle_client, args=(conn, addr), daemon=True)
        thread.start()


if __name__ == "__main__":
    start_server()