import customtkinter as ctk

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

ROLES = {
    "Учасник": {"level": 1, "color": "#A0A8B0", "badge": "[Учасник]"},
    "Модератор": {"level": 2, "color": "#3B8ED0", "badge": "[Модератор]"},
    "Адмін": {"level": 3, "color": "#E05252", "badge": "[Адмін]"},
}


class RoleChatApp(ctk.CTk):
    def init(self):
        super().init()
        self.title("Чат із ролями — CustomTkinter")
        self.geometry("760x500")

        self.current_user = "Гравець_1"
        self.current_role = "Учасник"
        self.muted_users = set()

        self.grid_columnconfigure(0, weight=3)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Верхня панель: вибір імені та ролі для тесту
        top_bar = ctk.CTkFrame(self)
        top_bar.grid(row=0, column=0, columnspan=2, padx=10, pady=(10, 5), sticky="ew")

        ctk.CTkLabel(top_bar, text="Нік:").pack(side="left", padx=(10, 4))
        self.nick_entry = ctk.CTkEntry(top_bar, width=140)
        self.nick_entry.insert(0, self.current_user)
        self.nick_entry.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(top_bar, text="Роль:").pack(side="left", padx=(0, 4))
        self.role_menu = ctk.CTkOptionMenu(
            top_bar,
            values=list(ROLES.keys()),
            command=self.on_role_change,
            width=140,
        )
        self.role_menu.set(self.current_role)
        self.role_menu.pack(side="left", padx=(0, 10))

        self.clear_btn = ctk.CTkButton(
            top_bar, text="Очистити чат", width=110, command=self.clear_chat
        )
        self.clear_btn.pack(side="right", padx=10)

        # Стрічка повідомлень
        self.chat_feed = ctk.CTkScrollableFrame(self, label_text="Повідомлення")
        self.chat_feed.grid(row=1, column=0, padx=(10, 5), pady=5, sticky="nsew")

        # Бічна панель учасників і модерації
        side_panel = ctk.CTkFrame(self)
        side_panel.grid(row=1, column=1, padx=(5, 10), pady=5, sticky="nsew")
        ctk.CTkLabel(side_panel, text="Учасники", font=ctk.CTkFont(weight="bold")).pack(
            pady=(10, 6)
        )

        self.users_list = ctk.CTkFrame(side_panel, fg_color="transparent")
        self.users_list.pack(fill="both", expand=True, padx=8)

        self.sample_users = [
            ("Олена", "Адмін"),
            ("Макс", "Модератор"),
            ("Гравець_1", "Учасник"),
        ]
        self.refresh_users_panel()

        # Нижній рядок введення
        bottom_bar = ctk.CTkFrame(self)
        bottom_bar.grid(row=2, column=0, columnspan=2, padx=10, pady=(5, 10), sticky="ew")
        bottom_bar.grid_columnconfigure(0, weight=1)

        self.msg_entry = ctk.CTkEntry(bottom_bar, placeholder_text="Напиши повідомлення...")
        self.msg_entry.grid(row=0, column=0, padx=(10, 6), pady=8, sticky="ew")
        self.msg_entry.bind("<Return>", lambda event: self.send_message())

        self.send_btn = ctk.CTkButton(bottom_bar, text="Надіслати", width=100, command=self.send_message)
        self.send_btn.grid(row=0, column=1, padx=(0, 10), pady=8)

        self.add_system_message("Чат запущено. Змінюй роль зверху, щоб перевірити права.")

    def on_role_change(self, new_role: str):
        self.current_role = new_role
        self.add_system_message(f"Твоя поточна роль: {new_role}")
        self.refresh_users_panel()

    def has_permission(self, required_level: int) -> bool:
        return ROLES[self.current_role]["level"] >= required_level

    def send_message(self):
        nick = self.nick_entry.get().strip() or "Анонім"
        text = self.msg_entry.get().strip()
        if not text:
            return

        if nick in self.muted_users:
            self.add_system_message(f"{nick} зараз у муті й не може писати.")
            return
# Підтримка простих команд модерації/адміна
        if text.startswith("/mute "):
            target = text.removeprefix("/mute ").strip()
            if not self.has_permission(2):
                self.add_system_message("Помилка: мутити можуть лише Модератор і Адмін.")
                return
            self.muted_users.add(target)
            self.add_system_message(f"Користувача {target} замучено.")
            self.msg_entry.delete(0, "end")
            self.refresh_users_panel()
            return

        role_info = ROLES[self.current_role]
        row = ctk.CTkFrame(self.chat_feed, fg_color="transparent")
        row.pack(fill="x", pady=2, padx=4, anchor="w")

        badge = ctk.CTkLabel(
            row,
            text=f"{role_info['badge']} {nick}:",
            text_color=role_info["color"],
            font=ctk.CTkFont(weight="bold"),
        )
        badge.pack(side="left", padx=(0, 6))

        body = ctk.CTkLabel(row, text=text, wraplength=420, justify="left")
        body.pack(side="left")

        self.msg_entry.delete(0, "end")

    def add_system_message(self, text: str):
        lbl = ctk.CTkLabel(
            self.chat_feed,
            text=f"— {text} —",
            text_color="#8E96A0",
            font=ctk.CTkFont(size=12, slant="italic"),
        )
        lbl.pack(pady=3)

    def clear_chat(self):
        if not self.has_permission(3):
            self.add_system_message("Помилка: очистити чат може лише Адмін.")
            return
        for widget in self.chat_feed.winfo_children():
            widget.destroy()
        self.add_system_message("Історію чату очищено адміністратором.")

    def refresh_users_panel(self):
        for widget in self.users_list.winfo_children():
            widget.destroy()

        nick = self.nick_entry.get().strip() or "Гравець_1"
        active_list = [(nick, self.current_role)] + [
            u for u in self.sample_users if u[0] != nick
        ]

        for user_name, role_name in active_list:
            info = ROLES[role_name]
            status = " [MUTED]" if user_name in self.muted_users else ""
            item = ctk.CTkFrame(self.users_list)
            item.pack(fill="x", pady=3)

            lbl = ctk.CTkLabel(
                item,
                text=f"{user_name}{status}\n{role_name}",
                text_color=info["color"],
                justify="left",
                anchor="w",
            )
            lbl.pack(side="left", padx=8, pady=4)

            if self.has_permission(2) and user_name != nick:
                btn_text = "Unmute" if user_name in self.muted_users else "Mute"
                btn = ctk.CTkButton(
                    item,
                    text=btn_text,
                    width=60,
                    height=24,
                    command=lambda u=user_name: self.toggle_mute(u),
                )
                btn.pack(side="right", padx=6)

    def toggle_mute(self, user_name: str):
        if not self.has_permission(2):
            return
        if user_name in self.muted_users:
            self.muted_users.remove(user_name)
            self.add_system_message(f"З {user_name} знято мут.")
        else:
            self.muted_users.add(user_name)
            self.add_system_message(f"{user_name} отримав мут.")
        self.refresh_users_panel()


if __name__ == "main":
    app = RoleChatApp()
    app.mainloop()