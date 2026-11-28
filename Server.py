import json
import os
import queue
import socket
import threading
import time

import customtkinter as ctk

HOST = "127.0.0.1"
PORT = 1488
ROLES_FILE = "roles.json"

ROLE_ADMIN = "Адмін"
ROLE_MOD = "Модератор"
ROLE_MEMBER = "Учасник"
ROLES = [ROLE_ADMIN, ROLE_MOD, ROLE_MEMBER]
ROLE_LEVEL = {ROLE_ADMIN: 3, ROLE_MOD: 2, ROLE_MEMBER: 1}
SERVER_LEVEL = 99  # права сервера (GUI)

ROLE_ALIASES = {
    "admin": ROLE_ADMIN, "адмін": ROLE_ADMIN,
    "mod": ROLE_MOD, "moderator": ROLE_MOD, "модератор": ROLE_MOD,
    "member": ROLE_MEMBER, "учасник": ROLE_MEMBER,
}

HELP_TEXT = (
    "Команди: /help, /users, "
    "/role <нік> <admin|mod|member> (Адмін), "
    "/kick <нік> (Адмін, Модератор)"
)


class ChatServer:
    def init(self, ui_queue):
        self.ui_queue = ui_queue
        self.sock = None
        self.running = False
        self.clients = {}  # conn -> {"nick": str, "role": str}
        self.lock = threading.Lock()
        self.roles = self.load_roles()

    # ---------- ролі ----------
    def load_roles(self):
        if os.path.exists(ROLES_FILE):
            try:
                with open(ROLES_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (OSError, json.JSONDecodeError):
                pass
        return {}

    def save_roles(self):
        try:
            with open(ROLES_FILE, "w", encoding="utf-8") as f:
                json.dump(self.roles, f, ensure_ascii=False, indent=2)
        except OSError as e:
            self.log(f"Не вдалося зберегти ролі: {e}")

    def assign_role(self, nick):
        """Нік, якого ще нема в базі: першим Адміном стає перший користувач, далі — Учасник."""
        with self.lock:
            if nick in self.roles:
                return self.roles[nick]
            role = ROLE_ADMIN if ROLE_ADMIN not in self.roles.values() else ROLE_MEMBER
            self.roles[nick] = role
            self.save_roles()
            return role

    # ---------- запуск / зупинка ----------
    def start(self):
        if self.running:
            return
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((HOST, PORT))
        self.sock.listen()
        self.running = True
        threading.Thread(target=self.accept_loop, daemon=True).start()
        self.log(f"Сервер запущено на {HOST}:{PORT}")

    def stop(self):
        if not self.running:
            return
        self.running = False
        with self.lock:
            conns = list(self.clients.keys())
        for c in conns:
            self.close_conn(c)
        try:
            self.sock.close()
        except OSError:
            pass
        self.log("Сервер зупинено")
        self.ui_queue.put(("users", []))

    def accept_loop(self):
        while self.running:
            try:
                conn, addr = self.sock.accept()
            except OSError:
                break
            threading.Thread(target=self.handle_client, args=(conn, addr), daemon=True).start()

    # ---------- утиліти ----------
    def log(self, text):
        self.ui_queue.put(("log", f"[{time.strftime('%H:%M:%S')}] {text}"))

    def send(self, conn, data):
        try:
            conn.sendall((json.dumps(data, ensure_ascii=False) + "\n").encode("utf-8"))
        except OSError:
            pass

    def broadcast(self, data):
        with self.lock:
            conns = list(self.clients.keys())
        for c in conns:
            self.send(c, data)

    def close_conn(self, conn):
        try:
            conn.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            conn.close()
        except OSError:
            pass

    def find_conn(self, nick):
        with self.lock:
            for c, info in self.clients.items():
                if info["nick"].lower() == nick.lower():
                    return c
        return None

    def broadcast_users(self):
        with self.lock:
            users = [{"nick": i["nick"], "role": i["role"]} for i in self.clients.values()]
        self.broadcast({"type": "users", "users": users})
        self.ui_queue.put(("users", [(u["nick"], u["role"]) for u in users]))

    # ---------- обробка клієнта ----------
    def handle_client(self, conn, addr):
        registered = False
        nick = None
        try:
            f = conn.makefile("r", encoding="utf-8", newline="\n")
            line = f.readline()
            if not line:
                return
            data = json.loads(line)
            if data.get("type") != "login":
                return

            nick = str(data.get("nick", "")).strip()[:20]
            if not nick or self.find_conn(nick):
                self.send(conn, {"type": "error", "text": "Нік порожній або вже зайнятий"})
                return

            role = self.assign_role(nick)
            with self.lock:
                self.clients[conn] = {"nick": nick, "role": role}
            registered = True

            self.send(conn, {"type": "login_ok", "nick": nick, "role": role})
            self.send(conn, {"type": "system", "text": HELP_TEXT})
            self.broadcast({"type": "system", "text": f"{nick} ({role}) приєднався"})
            self.broadcast_users()
            self.log(f"{nick} ({role}) підключився з {addr[0]}:{addr[1]}")

            for line in f:
                msg = json.loads(line)
                if msg.get("type") == "msg":
                    text = str(msg.get("text", "")).strip()
                    if text:
                        self.handle_text(conn, text)
        except (OSError, ValueError):
            pass
        finally:
            with self.lock:
                self.clients.pop(conn, None)
            self.close_conn(conn)
            if registered:
                self.broadcast({"type": "system", "text": f"{nick} вийшов з чату"})
                self.broadcast_users()
                self.log(f"{nick} відключився")

    def handle_text(self, conn, text):
        with self.lock:
            info = dict(self.clients.get(conn, {}))
        if not info:
            return
        if text.startswith("/"):
            self.handle_command(conn, info, text)
            return
        self.broadcast({
            "type": "msg",
            "nick": info["nick"],
            "role": info["role"],
            "text": text,
            "time": time.strftime("%H:%M"),
        })
        self.log(f"[{info['role']}] {info['nick']}: {text}")

    def handle_command(self, conn, info, text):
        parts = text.split()
        cmd = parts[0].lower()
        level = ROLE_LEVEL[info["role"]]

        def reply(t):
            self.send(conn, {"type": "system", "text": t})

        if cmd == "/help":
            reply(HELP_TEXT)
        elif cmd == "/users":
            with self.lock:
                names = ", ".join(f"{i['nick']} ({i['role']})" for i in self.clients.values())
            reply(f"Онлайн: {names}")
        elif cmd == "/role":
            if info["role"] != ROLE_ADMIN:
                reply("Змінювати ролі може лише Адмін")
            elif len(parts) != 3 or parts[2].lower() not in ROLE_ALIASES:
                reply("Використання: /role <нік> <admin|mod|member>")
            else:
                reply(self.set_role(parts[1], ROLE_ALIASES[parts[2].lower()], info["nick"]))
        elif cmd == "/kick":
            if level < ROLE_LEVEL[ROLE_MOD]:
                reply("Недостатньо прав")
            elif len(parts) != 2:
                reply("Використання: /kick <нік>")
            else:
                reply(self.kick(parts[1], level, info["nick"]))
        else:
            reply("Невідома команда. /help — список команд")

    def set_role(self, nick, new_role, by):
        conn = self.find_conn(nick)
        with self.lock:
            real_nick = self.clients[conn]["nick"] if conn else nick
            if not conn and real_nick not in self.roles:
                return f"Користувача {nick} не знайдено"
            self.roles[real_nick] = new_role
            if conn:
                self.clients[conn]["role"] = new_role
            self.save_roles()
        self.broadcast({"type": "system", "text": f"{by} призначив {real_nick} роль: {new_role}"})
        if conn:
            self.send(conn, {"type": "role_changed", "role": new_role})
        self.broadcast_users()
        self.log(f"{by} призначив {real_nick} роль {new_role}")
        return f"Роль {real_nick} змінено на {new_role}"

    def kick(self, nick, actor_level, by):
        conn = self.find_conn(nick)
        if not conn:
            return f"Користувача {nick} не знайдено онлайн"
        with self.lock:
            target = dict(self.clients[conn])
        if actor_level != SERVER_LEVEL and ROLE_LEVEL[target["role"]] >= actor_level:
            return "Не можна кікнути користувача з такою самою або вищою роллю"
        self.send(conn, {"type": "kicked", "text": f"Вас вигнав {by}"})
        self.close_conn(conn)
        self.log(f"{by} кікнув {target['nick']}")
        return f"{target['nick']} кікнуто"


class ServerApp(ctk.CTk):
    def init(self):
        super().init()
        self.title("Chat Server")
        self.geometry("900x520")
        ctk.set_appearance_mode("dark")

        self.ui_queue = queue.Queue()
        self.server = ChatServer(self.ui_queue)

        self.grid_columnconfigure(0, weight=3)
        self.grid_columnconfigure(1, weight=2)
        self.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(self)
        top.grid(row=0, column=0, columnspan=2, sticky="ew", padx=10, pady=10)
        self.status = ctk.CTkLabel(top, text="● Зупинено", text_color="#e74c3c")
        self.status.pack(side="left", padx=10, pady=8)
        self.btn = ctk.CTkButton(top, text="Запустити", command=self.toggle)
        self.btn.pack(side="right", padx=10, pady=8)

        self.log_box = ctk.CTkTextbox(self, state="disabled")
        self.log_box.grid(row=1, column=0, sticky="nsew", padx=(10, 5), pady=(0, 10))

        self.users_frame = ctk.CTkScrollableFrame(self, label_text="Користувачі онлайн")
        self.users_frame.grid(row=1, column=1, sticky="nsew", padx=(5, 10), pady=(0, 10))

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(100, self.poll_queue)

    def toggle(self):
        if self.server.running:
            self.server.stop()
            self.status.configure(text="● Зупинено", text_color="#e74c3c")
            self.btn.configure(text="Запустити")
        else:
            try:
                self.server.start()
            except OSError as e:
                self.append_log(f"Помилка запуску: {e}")
                return
            self.status.configure(text=f"● Працює ({HOST}:{PORT})", text_color="#2ecc71")
            self.btn.configure(text="Зупинити")

    def append_log(self, text):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", text + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def refresh_users(self, users):
        for w in self.users_frame.winfo_children():
            w.destroy()
        for nick, role in users:
            row = ctk.CTkFrame(self.users_frame)
            row.pack(fill="x", pady=3)
            ctk.CTkLabel(row, text=nick, width=90, anchor="w").pack(side="left", padx=6)
            menu = ctk.CTkOptionMenu(
                row, values=ROLES, width=110,
                command=lambda r, n=nick: self.server.set_role(n, r, "Сервер"), )
            menu.set(role)
            menu.pack(side="left", padx=4)
            ctk.CTkButton(
                row, text="Кік", width=50, fg_color="#c0392b", hover_color="#962d22",
                command=lambda n=nick: self.append_log(self.server.kick(n, SERVER_LEVEL, "Сервер")),
            ).pack(side="right", padx=6)

    def poll_queue(self):
        try:
            while True:
                kind, payload = self.ui_queue.get_nowait()
                if kind == "log":
                    self.append_log(payload)
                elif kind == "users":
                    self.refresh_users(payload)
        except queue.Empty:
            pass
        self.after(100, self.poll_queue)

    def on_close(self):
        self.server.stop()
        self.destroy()



ServerApp().mainloop()