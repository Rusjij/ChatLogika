import queue
import socket
import threading

import customtkinter as ctk

HOST = "127.0.0.1"
PORT = 1488

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class ChatApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("РП-чат")
        self.geometry("720x520")
        self.minsize(520, 380)

        self.sock = None
        self.incoming = queue.Queue()
        self.connected = False

        self.login_frame = None
        self.chat_frame = None
        self.build_login()

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(100, self.process_queue)

    # ---------- Вікно входу ----------
    def build_login(self):
        self.login_frame = ctk.CTkFrame(self)
        self.login_frame.pack(expand=True)

        ctk.CTkLabel(self.login_frame, text="Вхід у РП-чат",
                     font=ctk.CTkFont(size=22, weight="bold")).pack(padx=40, pady=(30, 15))

        self.nick_entry = ctk.CTkEntry(self.login_frame, width=240, placeholder_text="Ваш нік")
        self.nick_entry.pack(pady=5)

        self.host_entry = ctk.CTkEntry(self.login_frame, width=240, placeholder_text="Сервер")
        self.host_entry.insert(0, HOST)
        self.host_entry.pack(pady=5)

        self.port_entry = ctk.CTkEntry(self.login_frame, width=240, placeholder_text="Порт")
        self.port_entry.insert(0, str(PORT))
        self.port_entry.pack(pady=5)

        self.error_label = ctk.CTkLabel(self.login_frame, text="", text_color="#ff6b6b")
        self.error_label.pack(pady=(5, 0))

        ctk.CTkButton(self.login_frame, text="Увійти", width=240,
                      command=self.connect).pack(padx=40, pady=(10, 30))

        self.nick_entry.bind("<Return>", lambda e: self.connect())
        self.nick_entry.focus()

    # ---------- Вікно чату ----------
    def build_chat(self):
        self.chat_frame = ctk.CTkFrame(self)
        self.chat_frame.pack(fill="both", expand=True, padx=10, pady=10)
        self.chat_frame.grid_rowconfigure(0, weight=1)
        self.chat_frame.grid_columnconfigure(0, weight=1)

        self.textbox = ctk.CTkTextbox(self.chat_frame, wrap="word", state="disabled")
        self.textbox.grid(row=0, column=0, columnspan=2, sticky="nsew", pady=(0, 8))

        # Кольорові теги (tag_config звертається до внутрішнього tkinter.Text)
        self.textbox.tag_config("system", foreground="#f1c40f")
        self.textbox.tag_config("private", foreground="#c39bd3")
        self.textbox.tag_config("action", foreground="#58d68d")
        self.textbox.tag_config("dice", foreground="#5dade2")
        self.textbox.tag_config("admin", foreground="#ff6b6b")
        self.textbox.tag_config("moderator", foreground="#f39c12")

        self.msg_entry = ctk.CTkEntry(self.chat_frame,
                                      placeholder_text="Повідомлення або /команда (/help)")
        self.msg_entry.grid(row=1, column=0, sticky="ew", padx=(0, 8))
        self.msg_entry.bind("<Return>", lambda e: self.send_message())

        ctk.CTkButton(self.chat_frame, text="Надіслати", width=100,
                      command=self.send_message).grid(row=1, column=1)

        self.msg_entry.focus()

    # ---------- Підключення ----------
    def connect(self):
        nick = self.nick_entry.get().strip()
        host = self.host_entry.get().strip() or HOST
        try:
            port = int(self.port_entry.get().strip() or PORT)
        except ValueError:
            self.error_label.configure(text="Порт має бути числом.")
            return

        if not nick or len(nick) > 20 or " " in nick:
            self.error_label.configure(text="Нік: 1–20 символів, без пробілів.")
            return

        try:
            self.sock = socket.create_connection((host, port), timeout=5)
            self.sock.settimeout(None)
        except OSError:
            self.error_label.configure(text="Не вдалося підключитися до сервера.")
            return

        self.connected = True
        # Сервер надсилає "NICK?" — відповідаємо одразу, відповідь буде першим рядком
        self.send_raw(nick)

        self.login_frame.destroy()
        self.build_chat()

        threading.Thread(target=self.receive_loop, daemon=True).start()

    # ---------- Мережа ----------
    def send_raw(self, text):
        try:
            self.sock.sendall((text + "\n").encode("utf-8"))
        except OSError:
            self.connected = False

    def receive_loop(self):
        buf = b""
        try:
            while True:
                data = self.sock.recv(4096)
                if not data:
                    break
                buf += data
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    self.incoming.put(line.decode("utf-8", errors="replace"))
        except OSError:
            pass
        self.incoming.put(None)  # сигнал розриву з'єднання

    def send_message(self):
        text = self.msg_entry.get().strip()
        if not text or not self.connected:
            return
        self.send_raw(text)
        self.msg_entry.delete(0, "end")

    # ---------- Оновлення інтерфейсу (лише з головного потоку) ----------
    def process_queue(self):
        try:
            while True:
                line = self.incoming.get_nowait()
                if line is None:
                    self.connected = False
                    self.append("[СИСТЕМА] З'єднання з сервером втрачено.", "system")
                elif line != "NICK?":
                    self.append(line, self.pick_tag(line))
        except queue.Empty:
            pass
        self.after(100, self.process_queue)

    @staticmethod
    def pick_tag(line):
        if line.startswith("[СИСТЕМА]") or line.startswith("Онлайн:") or line.startswith("Команди:"):
            return "system"
        if line.startswith("[Приватно"):
            return "private"
        if line.startswith("* "):
            return "action"
        if line.startswith("🎲"):
            return "dice"
        if line.startswith("[Адмін]"):
            return "admin"
        if line.startswith("[Модератор]"):
            return "moderator"
        return None

    def append(self, text, tag=None):
        if not hasattr(self, "textbox"):
            return
        self.textbox.configure(state="normal")
        if tag:
            self.textbox.insert("end", text + "\n", tag)
        else:
            self.textbox.insert("end", text + "\n")
        self.textbox.configure(state="disabled")
        self.textbox.see("end")

    def on_close(self):
        self.connected = False
        if self.sock:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self.sock.close()
        self.destroy()


if __name__ == "__main__":
    ChatApp().mainloop()
