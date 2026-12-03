import random
import re
import socket
import threading

HOST = "127.0.0.1"
PORT = 1488

ADMIN = "Адмін"
MEMBER = "Учасник"

clients = {}       # nick -> socket
admin_nick = None  # нік першого учасника цієї сесії сервера
lock = threading.Lock()


def get_role(nick):
    return ADMIN if nick == admin_nick else MEMBER


def send(sock, text):
    try:
        sock.sendall((text + "\n").encode("utf-8"))
    except OSError:
        pass


def broadcast(text):
    with lock:
        targets = list(clients.values())
    for s in targets:
        send(s, text)


def system(text):
    broadcast(f"[СИСТЕМА] {text}")


HELP = (
    "Команди:\n"
    "/me <дія>          — рольова дія\n"
    "/roll <NdM>        — кинути кубики, напр. /roll 2d6\n"
    "/w <нік> <текст>   — приватне повідомлення\n"
    "/users             — хто онлайн\n"
    "/kick <нік>        — вигнати користувача (лише Адмін)"
)


def handle_command(nick, sock, line):
    parts = line.split(maxsplit=2)
    cmd = parts[0].lower()

    if cmd == "/help":
        send(sock, HELP)

    elif cmd == "/me":
        action = line[3:].strip()
        if action:
            broadcast(f"* {nick} {action} *")

    elif cmd == "/roll":
        m = re.fullmatch(r"(\d{1,2})d(\d{1,3})", parts[1]) if len(parts) > 1 else None
        if not m or int(m.group(1)) < 1 or int(m.group(2)) < 2:
            send(sock, "[СИСТЕМА] Використання: /roll 2d6")
            return
        n, sides = int(m.group(1)), int(m.group(2))
        rolls = [random.randint(1, sides) for _ in range(n)]
        broadcast(f"🎲 {nick} кидає {n}d{sides}: {rolls} = {sum(rolls)}")

    elif cmd == "/w":
        if len(parts) < 3:
            send(sock, "[СИСТЕМА] Використання: /w <нік> <текст>")
            return
        target, text = parts[1], parts[2]
        with lock:
            t_sock = clients.get(target)
        if not t_sock:
            send(sock, f"[СИСТЕМА] {target} не в мережі.")
            return
        send(t_sock, f"[Приватно від {nick}] {text}")
        send(sock, f"[Приватно для {target}] {text}")

    elif cmd == "/users":
        with lock:
            names = list(clients)
        send(sock, "Онлайн: " + ", ".join(f"{n} ({get_role(n)})" for n in names))

    elif cmd == "/kick":
        if get_role(nick) != ADMIN:
            send(sock, "[СИСТЕМА] Тільки Адмін може виганяти.")
            return
        if len(parts) < 2:
            send(sock, "[СИСТЕМА] Використання: /kick <нік>")
            return
        target = parts[1]
        with lock:
            t_sock = clients.get(target)
        if not t_sock:
            send(sock, f"[СИСТЕМА] {target} не в мережі.")
        elif target == nick:
            send(sock, "[СИСТЕМА] Себе вигнати не можна.")
        else:
            send(t_sock, "[СИСТЕМА] Вас вигнали з чату.")
            try:
                t_sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            system(f"{target} був вигнаний.")

    else:
        send(sock, "[СИСТЕМА] Невідома команда. /help — список команд.")


def read_lines(sock):
    buf = b""
    while True:
        data = sock.recv(4096)
        if not data:
            return
        buf += data
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            yield line.decode("utf-8", errors="replace").strip()


def cleanup(nick, sock):
    if nick:
        with lock:
            removed = clients.pop(nick, None)
        if removed:
            system(f"{nick} покинув чат.")
    try:
        sock.close()
    except OSError:
        pass


def handle_client(sock, addr):
    global admin_nick
    nick = None
    try:
        lines = read_lines(sock)
        send(sock, "NICK?")
        candidate = next(lines, "").strip()

        with lock:
            if not candidate or len(candidate) > 20 or " " in candidate or candidate in clients:
                ok = False
            else:
                ok = True
                clients[candidate] = sock
                # Перший учасник сесії завжди Адмін, усі інші — Учасники
                if admin_nick is None:
                    admin_nick = candidate
        if not ok:
            send(sock, "[СИСТЕМА] Нік порожній, задовгий або зайнятий.")
            return
        nick = candidate

        send(sock, f"[СИСТЕМА] Вітаємо, {nick}! Ваша роль: {get_role(nick)}. /help — команди.")
        system(f"{nick} ({get_role(nick)}) приєднався до чату.")

        for line in lines:
            if not line:
                continue
            if line.startswith("/"):
                handle_command(nick, sock, line)
            else:
                broadcast(f"[{get_role(nick)}] {nick}: {line}")
    except OSError:
        pass
    finally:
        cleanup(nick, sock)


def main():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((HOST, PORT))
    server.listen()
    print(f"Сервер запущено на {HOST}:{PORT}")
    try:
        while True:
            sock, addr = server.accept()
            threading.Thread(target=handle_client, args=(sock, addr), daemon=True).start()
    except KeyboardInterrupt:
        print("Сервер зупинено.")
    finally:
        server.close()


if __name__ == "__main__":
    main()

    def on_close(self):
        self.server.stop()
        self.destroy()



ServerApp().mainloop()
