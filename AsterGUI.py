import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import threading
import queue
import copy
import subprocess
import platform
import re
from ssh_transport import OpenSSHTransport

# === Theme Palettes ===
LIGHT_COLORS = {
    'bg_dark': '#f4f6f8',
    'bg_card': '#ffffff',
    'bg_card_hover': '#eef2f6',
    'bg_input': '#ffffff',
    'border': '#cbd5e1',
    'text': '#172b4d',
    'text_dim': '#52647a',
    'accent': '#2563eb',
    'accent_hover': '#1d4ed8',
    'success': '#15803d',
    'warning': '#a16207',
    'error': '#b42318',
    'endpoint': '#2563eb',
    'auth': '#15803d',
    'aor': '#c2410c',
    'shadow': '#e2e8f0',
}

CURRENT_THEME = LIGHT_COLORS

TYPE_STYLES = {
    'endpoint': {'color_key': 'endpoint', 'icon': '', 'label': 'Endpoint'},
    'auth':     {'color_key': 'auth',     'icon': '', 'label': 'Authentication'},
    'aor':      {'color_key': 'aor',      'icon': '', 'label': 'Address of Record'},
}

CONFIG_PATHS = {
    'pjsip.conf': '/etc/asterisk/pjsip.conf',
    'asterisk.conf': '/etc/asterisk/asterisk.conf',
    'features.conf': '/etc/asterisk/features.conf',
    'res_parking.conf': '/etc/asterisk/res_parking.conf',
    'voicemail.conf': '/etc/asterisk/voicemail.conf',
    'extensions.conf': '/etc/asterisk/extensions.conf',
}

RELOAD_COMMANDS = {
    'pjsip.conf': 'pjsip reload',
    'features.conf': 'features reload',
    'extensions.conf': 'dialplan reload',
    'voicemail.conf': 'voicemail reload',
}


def get_default_gateway():
    """Cross-platform default gateway detection."""
    try:
        system = platform.system()
        if system == "Linux":
            output = subprocess.check_output(["ip", "route", "show", "default"], 
                                            stderr=subprocess.DEVNULL, timeout=2).decode()
            parts = output.split()
            if "via" in parts:
                return parts[parts.index("via") + 1]
        elif system == "Windows":
            output = subprocess.check_output(["route", "print", "0.0.0.0"], 
                                            stderr=subprocess.DEVNULL, timeout=2).decode()
            for line in output.splitlines():
                if "0.0.0.0" in line:
                    parts = line.split()
                    if len(parts) >= 3 and parts[1] == "0.0.0.0":
                        return parts[2]
        elif system == "Darwin":
            output = subprocess.check_output(["netstat", "-nr"], 
                                            stderr=subprocess.DEVNULL, timeout=2).decode()
            for line in output.splitlines():
                if line.startswith("default"):
                    parts = line.split()
                    if len(parts) >= 2:
                        return parts[1]
    except Exception:
        pass
    return "192.168.1.1"


class ExtensionBlock:
    """A modern, color-coded, collapsible extension card."""
    def __init__(self, parent, ext_name, data, app_instance):
        self.parent = parent
        self.ext_name = ext_name
        self.data = data
        self.app = app_instance
        self.is_expanded = False
        self.entries = {}
        
        # Shadow frame
        self.shadow = tk.Frame(parent, bg=CURRENT_THEME['shadow'])
        self.shadow.pack(fill=tk.X, pady=8, padx=12)
        
        # Main card frame
        self.frame = tk.Frame(self.shadow, bg=CURRENT_THEME['bg_card'], 
                              highlightbackground=CURRENT_THEME['border'], 
                              highlightthickness=1)
        self.frame.pack(fill=tk.X, padx=2, pady=2)
        
        self._build_header()
        self.content = tk.Frame(self.frame, bg=CURRENT_THEME['bg_card'])
        self._build_content()
        
    def _build_header(self):
        self.header = tk.Frame(self.frame, bg=CURRENT_THEME['bg_card'], cursor='hand2')
        self.header.pack(fill=tk.X, padx=15, pady=12)
        self.header.bind('<Button-1>', lambda e: self.toggle())
        
        # Colored indicator bar
        indicator = tk.Frame(self.header, bg=CURRENT_THEME['accent'], width=4)
        indicator.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 12))
        
        # LEFT SIDE: Action buttons (moved here to avoid accidental clicks)
        btn_frame = tk.Frame(self.header, bg=CURRENT_THEME['bg_card'])
        btn_frame.pack(side=tk.LEFT, padx=(0, 15))
        
        self.dup_btn = self._make_action_btn(btn_frame, "Duplicate", self.duplicate, CURRENT_THEME['accent'])
        self.del_btn = self._make_action_btn(btn_frame, "Remove", self.remove, CURRENT_THEME['error'])
        
        # CENTER: Title
        title_frame = tk.Frame(self.header, bg=CURRENT_THEME['bg_card'])
        title_frame.pack(side=tk.LEFT, fill=tk.X, expand=True)
        title_frame.bind('<Button-1>', lambda e: self.toggle())
        
        tk.Label(title_frame, text=self.ext_name, 
                 font=('Segoe UI', 13, 'bold'), 
                 bg=CURRENT_THEME['bg_card'], fg=CURRENT_THEME['text'],
                 anchor='w').pack(fill=tk.X)
        title_frame.bind('<Button-1>', lambda e: self.toggle())
        
        # RIGHT SIDE: Toggle arrow only
        self.toggle_btn = self._make_icon_btn(self.header, "▼", self.toggle)
        
    def _make_icon_btn(self, parent, text, cmd):
        btn = tk.Label(parent, text=text, font=('Segoe UI', 12),
                       bg=CURRENT_THEME['bg_card'], fg=CURRENT_THEME['text_dim'],
                       cursor='hand2', padx=10, pady=4)
        btn.pack(side=tk.RIGHT, padx=2)
        btn.bind('<Button-1>', lambda e: cmd())
        btn.bind('<Enter>', lambda e: btn.config(fg=CURRENT_THEME['accent']))
        btn.bind('<Leave>', lambda e: btn.config(fg=CURRENT_THEME['text_dim']))
        return btn
        
    def _make_action_btn(self, parent, text, cmd, color):
        btn = tk.Label(parent, text=text, font=('Segoe UI', 9),
                       bg=CURRENT_THEME['bg_card'], fg=color,
                       cursor='hand2', padx=10, pady=4)
        btn.pack(side=tk.LEFT, padx=4)
        btn.bind('<Button-1>', lambda e: cmd())
        btn.bind('<Enter>', lambda e: btn.config(bg=CURRENT_THEME['bg_card_hover']))
        btn.bind('<Leave>', lambda e: btn.config(bg=CURRENT_THEME['bg_card']))
        return btn
        
    def _build_content(self):
        for type_name, fields in self.data.items():
            style = TYPE_STYLES.get(type_name, {'color_key': 'text_dim', 'icon': '', 'label': type_name})
            color = CURRENT_THEME[style['color_key']]
            
            # Section container with colored left border
            section_outer = tk.Frame(self.content, bg=CURRENT_THEME['bg_card'])
            section_outer.pack(fill=tk.X, pady=8, padx=15)
            
            # Colored left border
            color_bar = tk.Frame(section_outer, bg=color, width=3)
            color_bar.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))
            
            # Section content
            section_inner = tk.Frame(section_outer, bg=CURRENT_THEME['bg_input'],
                                     highlightbackground=CURRENT_THEME['border'],
                                     highlightthickness=1)
            section_inner.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            
            # Section header
            header = tk.Frame(section_inner, bg=CURRENT_THEME['bg_input'])
            header.pack(fill=tk.X, padx=12, pady=8)
            tk.Label(header, text=f"{style['icon']}  {style['label'].upper()}",
                     font=('Segoe UI', 9, 'bold'),
                     bg=CURRENT_THEME['bg_input'], fg=color).pack(side=tk.LEFT)
            
            # Fields
            fields_frame = tk.Frame(section_inner, bg=CURRENT_THEME['bg_input'])
            fields_frame.pack(fill=tk.X, padx=12, pady=(0, 10))
            
            row = 0
            for k, v in fields.items():
                tk.Label(fields_frame, text=k, 
                         font=('Consolas', 10),
                         bg=CURRENT_THEME['bg_input'], fg=CURRENT_THEME['text_dim'],
                         anchor='w', width=18).grid(row=row, column=0, sticky=tk.W, pady=3)
                entry = tk.Entry(fields_frame, font=('Consolas', 10),
                                 bg=CURRENT_THEME['bg_dark'], fg=CURRENT_THEME['text'],
                                 insertbackground=CURRENT_THEME['text'],
                                 highlightbackground=CURRENT_THEME['border'],
                                 highlightthickness=1,
                                 relief=tk.FLAT, width=40)
                entry.insert(0, v)
                entry.grid(row=row, column=1, sticky=tk.EW, pady=3, padx=(10, 0))
                entry.bind('<FocusIn>', lambda e, ent=entry: ent.config(highlightbackground=CURRENT_THEME['accent']))
                entry.bind('<FocusOut>', lambda e, ent=entry: ent.config(highlightbackground=CURRENT_THEME['border']))
                
                if type_name not in self.entries:
                    self.entries[type_name] = {}
                self.entries[type_name][k] = entry
                row += 1
                
            fields_frame.columnconfigure(1, weight=1)
            
            # Add field button
            add_btn = tk.Label(section_inner, text="+ Add field",
                               font=('Segoe UI', 9, 'italic'),
                               bg=CURRENT_THEME['bg_input'], fg=CURRENT_THEME['accent'],
                               cursor='hand2')
            add_btn.pack(anchor='w', padx=12, pady=(0, 10))
            add_btn.bind('<Button-1>', lambda e, sf=fields_frame, tn=type_name: self._add_field(sf, tn))
            add_btn.bind('<Enter>', lambda e: add_btn.config(fg=CURRENT_THEME['accent_hover']))
            add_btn.bind('<Leave>', lambda e: add_btn.config(fg=CURRENT_THEME['accent']))

    def _add_field(self, fields_frame, type_name):
        key = simpledialog.askstring("New Field", "Enter field name (e.g., 'context'):",
                                     parent=self.app.root)
        if not key: return
        val = simpledialog.askstring("New Field", f"Enter value for '{key}':",
                                     parent=self.app.root)
        if val is None: val = ""
        
        row = len(self.entries.get(type_name, {}))
        tk.Label(fields_frame, text=key, 
                 font=('Consolas', 10),
                 bg=CURRENT_THEME['bg_input'], fg=CURRENT_THEME['text_dim'],
                 anchor='w', width=18).grid(row=row, column=0, sticky=tk.W, pady=3)
        entry = tk.Entry(fields_frame, font=('Consolas', 10),
                         bg=CURRENT_THEME['bg_dark'], fg=CURRENT_THEME['text'],
                         insertbackground=CURRENT_THEME['text'],
                         highlightbackground=CURRENT_THEME['border'],
                         highlightthickness=1,
                         relief=tk.FLAT, width=40)
        entry.insert(0, val)
        entry.grid(row=row, column=1, sticky=tk.EW, pady=3, padx=(10, 0))
        
        if type_name not in self.entries:
            self.entries[type_name] = {}
        self.entries[type_name][key] = entry

    def toggle(self):
        if self.is_expanded:
            self.content.pack_forget()
            self.toggle_btn.config(text="▼")
        else:
            self.content.pack(fill=tk.X, padx=15, pady=(0, 15))
            self.toggle_btn.config(text="▲")
        self.is_expanded = not self.is_expanded
        self.app.update_scroll_region()
        
    def get_data(self):
        for type_name, fields in self.entries.items():
            for k, entry in fields.items():
                self.data[type_name][k] = entry.get()
        return self.data
        
    def remove(self):
        if messagebox.askyesno("Remove", f"Remove extension {self.ext_name}?", parent=self.app.root):
            self.shadow.destroy()
            if self in self.app.blocks:
                self.app.blocks.remove(self)
            self.app.update_scroll_region()
            
    def duplicate(self):
        new_name = simpledialog.askstring("Duplicate", 
                                          f"Enter new extension number/name (current is {self.ext_name}):",
                                          parent=self.app.root)
        if not new_name: return
        new_name = new_name.strip()
        if not re.fullmatch(r'[A-Za-z0-9_.-]+', new_name):
            messagebox.showerror("Error", "Use only letters, numbers, dots, underscores, and hyphens.", parent=self.app.root)
            return
        try:
            self.app._duplicate_extension(self, new_name)
        except ValueError as exc:
            messagebox.showerror("Error", str(exc), parent=self.app.root)
            return
        messagebox.showinfo(
            "Duplicated",
            f"Extension {new_name} and its linked PJSIP objects were added. Review and save the configuration.",
            parent=self.app.root,
        )


class ExtensionEditorDialog:
    FIELD_HELP = {
        "extension": ("endpoint", "section name", "Names the endpoint and usually its AOR. Keep it aligned with the dialplan extension."),
        "username": ("auth", "username", "The SIP digest-auth username sent by the phone. It may differ from the dialable extension."),
        "password": ("auth", "password", "SIP digest-auth password. Leave blank while editing to keep the current password."),
        "context": ("endpoint", "context", "Routes calls from this phone into a dialplan context. That context is defined in extensions.conf."),
        "allow": ("endpoint", "allow", "Comma-separated audio codecs. Peers need at least one codec in common."),
        "dtmf_mode": ("endpoint", "dtmf_mode", "How keypad tones are sent. rfc4733 is the common choice for current phones."),
        "transport": ("endpoint", "transport", "Optional transport section name, such as transport-udp. Defined in pjsip.conf."),
        "max_contacts": ("aor", "max_contacts", "Maximum simultaneous phone registrations for this address of record."),
        "remove_existing": ("aor", "remove_existing", "Replace an older contact when a phone registers beyond max_contacts."),
        "direct_media": ("endpoint", "direct_media", "Allow RTP to flow directly between phones. 'no' is more reliable across NAT and remote subnets."),
        "media_encryption": ("endpoint", "media_encryption", "RTP encryption policy. Both peers and the transport/network must support the selected mode."),
        "nat": ("endpoint", "rtp_symmetric / force_rport / rewrite_contact", "Common NAT support. These options help Asterisk reach phones behind home routers."),
        "callerid": ("endpoint", "callerid", "Caller ID presented by this endpoint. Dialplan policy can override it."),
        "mailboxes": ("endpoint", "mailboxes", "Voicemail state subscription. Create the mailbox separately in voicemail.conf, usually in the same context."),
        "call_group": ("endpoint", "call_group", "Group number(s) this phone can call-pickup."),
        "pickup_group": ("endpoint", "pickup_group", "Group number(s) this phone is allowed to pick up. Pickup behavior also needs a feature code in features.conf."),
    }

    def __init__(self, app, extension_name, groups, on_save):
        self.app = app
        self.extension_name = extension_name
        self.groups = groups or {}
        self.on_save = on_save
        self.endpoint = self.groups.get("endpoint", {})
        self.auth = {}
        self.aor = {}
        self._linked_names = {}

        auth_name = self._first_reference(self.endpoint.get("auth", ""))
        aor_name = self._first_reference(self.endpoint.get("aors", ""))
        self._linked_names.update(auth=auth_name, aor=aor_name)
        if app:
            pjsip_data = app._current_pjsip_data()
            self.auth = pjsip_data.get(auth_name, {}).get("auth", {})
            self.aor = pjsip_data.get(aor_name, {}).get("aor", {})

        self.window = tk.Toplevel(app.root)
        self.window.title("Add local extension" if extension_name is None else f"Edit extension {extension_name}")
        self.window.transient(app.root)
        self.window.grab_set()
        self.window.geometry("720x640")
        self.window.minsize(620, 420)
        self.values = {}
        self.field_widgets = {}
        self.field_labels = {}
        self.field_baseline = {}
        self._build()
        if self.extension_name is not None:
            nat_options = ("rtp_symmetric", "force_rport", "rewrite_contact")
            nat_values = [self.endpoint.get(option, "").strip().casefold() for option in nat_options]
            nat_baseline = (
                "NAT-friendly" if all(value == "yes" for value in nat_values)
                else "Disabled" if all(value == "no" for value in nat_values)
                else "Keep custom settings"
            )
            original_values = {
                "extension": self.extension_name,
                "username": self.auth.get("username", ""),
                "password": "",
                "context": self.endpoint.get("context", ""),
                "callerid": self.endpoint.get("callerid", ""),
                "mailboxes": self.endpoint.get("mailboxes", ""),
                "allow": self.endpoint.get("allow", ""),
                "dtmf_mode": self.endpoint.get("dtmf_mode", ""),
                "transport": self.endpoint.get("transport", ""),
                "direct_media": self.endpoint.get("direct_media", ""),
                "media_encryption": self.endpoint.get("media_encryption", ""),
                "nat": nat_baseline,
                "max_contacts": self.aor.get("max_contacts", ""),
                "remove_existing": self.aor.get("remove_existing", ""),
                "call_group": self.endpoint.get("call_group", ""),
                "pickup_group": self.endpoint.get("pickup_group", ""),
            }
            self.field_baseline.update(original_values)
            for name in self.values:
                self._update_field_state(name)

    @staticmethod
    def _first_reference(value):
        return next((part.strip() for part in value.split(",") if part.strip()), "")

    def _add_field(self, parent, row, name, label, value, help_key=None, choices=None, show=None, state=None):
        label_widget = ttk.Label(parent, text=label)
        label_widget.grid(row=row, column=0, sticky="w", padx=(8, 12), pady=4)
        variable = tk.StringVar(value=value)
        self.values[name] = variable
        if choices:
            widget = ttk.Combobox(parent, textvariable=variable, values=choices, state="readonly")
        else:
            widget = ttk.Entry(parent, textvariable=variable, show=show, state=state or "normal")
        widget.grid(row=row, column=1, sticky="ew", padx=4, pady=4)
        self.field_widgets[name] = widget
        self.field_labels[name] = label_widget
        self.field_baseline[name] = variable.get().strip()
        variable.trace_add("write", lambda *_args, key=name: self._update_field_state(key))
        self._update_field_state(name)
        if help_key:
            ttk.Button(
                parent,
                text="?",
                width=3,
                command=lambda key=help_key: self._show_help(key),
            ).grid(row=row, column=2, padx=(4, 8), pady=3)
        return widget

    def _update_field_state(self, name):
        changed = self.values[name].get().strip() != self.field_baseline[name]
        widget = self.field_widgets[name]
        if isinstance(widget, ttk.Combobox):
            widget.configure(style="Changed.TCombobox" if changed else "TCombobox")
        else:
            widget.configure(style="Changed.TEntry" if changed else "TEntry")
        self.field_labels[name].configure(style="Changed.TLabel" if changed else "TLabel")

    def _section(self, parent, title, row):
        frame = ttk.LabelFrame(parent, text=title, padding=8)
        frame.grid(row=row, column=0, sticky="ew", padx=12, pady=6)
        frame.columnconfigure(1, weight=1)
        return frame

    def _build(self):
        container = ttk.Frame(self.window)
        container.pack(fill="both", expand=True)
        canvas = tk.Canvas(
            container,
            background=CURRENT_THEME["bg_dark"],
            highlightthickness=0,
        )
        scrollbar = ttk.Scrollbar(container, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        outer = ttk.Frame(canvas, padding=8)
        canvas_window = canvas.create_window((0, 0), window=outer, anchor="nw")
        outer.bind(
            "<Configure>",
            lambda _event: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        canvas.bind(
            "<Configure>",
            lambda event: canvas.itemconfigure(canvas_window, width=event.width),
        )

        def scroll_dialog(event):
            if event.num == 4:
                canvas.yview_scroll(-1, "units")
            elif event.num == 5:
                canvas.yview_scroll(1, "units")
            elif event.delta:
                canvas.yview_scroll(int(-event.delta / 120), "units")

        self.window.bind("<MouseWheel>", scroll_dialog)
        self.window.bind("<Button-4>", scroll_dialog)
        self.window.bind("<Button-5>", scroll_dialog)
        identity = self._section(outer, "Identity and calling", 0)
        endpoint_name = self.extension_name or ""
        self.auth_locked = bool(self.auth) and self.auth.get("auth_type", "userpass") != "userpass"
        self._add_field(
            identity, 0, "extension", "Extension number", endpoint_name, "extension",
            state="disabled" if self.extension_name is not None and self.auth_locked else None,
        )
        self._add_field(
            identity, 1, "username", "SIP username",
            self.auth.get("username", endpoint_name), "username",
            state="disabled" if self.auth_locked else None,
        )
        self._add_field(
            identity, 2, "password", "SIP password", "", "password", show="*",
            state="disabled" if self.auth_locked else None,
        )
        if self.auth_locked:
            ttk.Label(
                identity,
                text="This auth object uses a non-userpass method; change its credentials in Advanced text.",
                wraplength=500,
            ).grid(row=6, column=0, columnspan=3, sticky="w", padx=8, pady=4)
        self._add_field(identity, 3, "context", "Dialplan context", self.endpoint.get("context", "from-internal"), "context")
        self._add_field(identity, 4, "callerid", "Caller ID", self.endpoint.get("callerid", ""), "callerid")
        self._add_field(identity, 5, "mailboxes", "Voicemail mailbox", self.endpoint.get("mailboxes", ""), "mailboxes")

        media = self._section(outer, "Audio and network", 1)
        self._add_field(media, 0, "allow", "Allowed codecs", self.endpoint.get("allow", "ulaw,alaw"), "allow")
        self._add_field(
            media, 1, "dtmf_mode", "DTMF mode", self.endpoint.get("dtmf_mode", "rfc4733"),
            "dtmf_mode", choices=("rfc4733", "auto", "inband", "info"),
        )
        self._add_field(media, 2, "transport", "Transport (optional)", self.endpoint.get("transport", ""), "transport")
        self._add_field(
            media, 3, "direct_media", "Direct media", self.endpoint.get("direct_media", "yes" if self.extension_name else "no"),
            "direct_media", choices=("no", "yes"),
        )
        self._add_field(
            media, 4, "media_encryption", "Media encryption", self.endpoint.get("media_encryption", ""),
            "media_encryption", choices=("", "no", "sdes", "dtls"),
        )
        nat_options = ("rtp_symmetric", "force_rport", "rewrite_contact")
        nat_values = [self.endpoint.get(option, "").strip().casefold() for option in nat_options]
        nat_default = (
            "NAT-friendly" if self.extension_name is None
            else "NAT-friendly" if all(value == "yes" for value in nat_values)
            else "Disabled" if all(value == "no" for value in nat_values)
            else "Keep custom settings"
        )
        self._add_field(
            media, 5, "nat", "NAT handling", nat_default, "nat",
            choices=("NAT-friendly", "Disabled", "Keep custom settings"),
        )

        capacity = self._section(outer, "Registration and pickup", 2)
        self._add_field(
            capacity, 0, "max_contacts", "Maximum registrations",
            self.aor.get("max_contacts", "1"), "max_contacts",
        )
        self._add_field(
            capacity, 1, "remove_existing", "Replace old registration",
            self.aor.get("remove_existing", "yes" if self.extension_name is None else "no"),
            "remove_existing", choices=("yes", "no"),
        )
        self._add_field(capacity, 2, "call_group", "Call group", self.endpoint.get("call_group", ""), "call_group")
        self._add_field(capacity, 3, "pickup_group", "Pickup group", self.endpoint.get("pickup_group", ""), "pickup_group")

        ttk.Label(
            outer,
            text=(
                "This extension uses a non-userpass authentication method; rename and credential edits require Advanced text."
                if self.auth_locked
                else "Changing the extension number creates new linked PJSIP objects. Any objects shared by other extensions are kept."
            ),
            wraplength=620,
        ).grid(row=3, column=0, sticky="w", padx=14, pady=5)
        buttons = ttk.Frame(outer)
        buttons.grid(row=4, column=0, sticky="e", padx=12, pady=8)
        ttk.Button(buttons, text="Cancel", command=self.window.destroy).pack(side="right", padx=4)
        ttk.Button(buttons, text="Save extension", command=self._submit).pack(side="right", padx=4)
        outer.columnconfigure(0, weight=1)
        self.window.bind("<Escape>", lambda event: self.window.destroy())

    def _show_help(self, key):
        section_type, option, explanation = self.FIELD_HELP[key]
        section_name = self.extension_name or "<extension>"
        if section_type == "auth":
            section_name = self._linked_names.get("auth") or f"{section_name}-auth"
        elif section_type == "aor":
            section_name = self._linked_names.get("aor") or section_name
        messagebox.showinfo(
            f"About {key.replace('_', ' ')}",
            f"{explanation}\n\nManual location: /etc/asterisk/pjsip.conf, "
            f"[{section_name}] (type={section_type}), {option}.",
            parent=self.window,
        )

    def _submit(self):
        values = {name: variable.get().strip() for name, variable in self.values.items()}
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", values["extension"]):
            messagebox.showerror("Invalid extension", "Use letters, numbers, dots, underscores, and hyphens.", parent=self.window)
            return
        if not values["context"]:
            messagebox.showerror("Invalid context", "The dialplan context cannot be empty.", parent=self.window)
            return
        if not values["allow"]:
            messagebox.showerror("No audio codecs", "Allow at least one audio codec for this phone.", parent=self.window)
            return
        try:
            max_contacts = int(values["max_contacts"])
        except ValueError:
            messagebox.showerror("Invalid registration limit", "Maximum registrations must be a positive number.", parent=self.window)
            return
        if max_contacts < 1:
            messagebox.showerror("Invalid registration limit", "Maximum registrations must be at least one.", parent=self.window)
            return
        if not self.extension_name and not values["password"]:
            messagebox.showerror("Missing SIP password", "Set an initial SIP password for this extension.", parent=self.window)
            return
        if (
            self.extension_name
            and not self.auth_locked
            and values["extension"] != self.extension_name
            and self.extension_name in values["username"]
        ):
            values["username"] = values["username"].replace(
                self.extension_name, values["extension"]
            )
        if any("\n" in value or "\r" in value for value in values.values()):
            messagebox.showerror("Invalid value", "Values cannot contain line breaks.", parent=self.window)
            return
        values["max_contacts"] = str(max_contacts)
        if self.on_save(self.extension_name, values) is False:
            return
        self.window.destroy()


class VoicemailMailboxDialog:
    def __init__(self, app, context, mailbox, details, on_save):
        self.app = app
        self.context = context
        self.mailbox = mailbox
        self.details = details or ("", "", "")
        self.extra_fields = self.details[3:]
        self.on_save = on_save
        self.window = tk.Toplevel(app.root)
        self.window.title("Add voicemail mailbox" if mailbox is None else f"Edit mailbox {mailbox}")
        self.window.transient(app.root)
        self.window.grab_set()
        self.window.geometry("520x370")
        self.variables = {}

        body = ttk.Frame(self.window, padding=16)
        body.pack(fill="both", expand=True)
        fields = (
            ("context", "Voicemail context", context, "Contexts are sections in voicemail.conf, commonly [default]."),
            ("mailbox", "Mailbox / extension", mailbox or "", "Mailbox number used by voicemail.conf and the PJSIP mailboxes option."),
            ("pin", "Mailbox PIN", self.details[0], "Mailbox PIN stored in voicemail.conf. Use a distinct PIN from the SIP password."),
            ("name", "Display name", self.details[1], "Name displayed in voicemail notifications."),
            ("email", "Email address", self.details[2], "Optional address used for voicemail email notifications."),
        )
        for row, (key, label, value, explanation) in enumerate(fields):
            ttk.Label(body, text=label).grid(row=row, column=0, sticky="w", padx=6, pady=5)
            variable = tk.StringVar(value=value)
            self.variables[key] = variable
            ttk.Entry(
                body,
                textvariable=variable,
                show="*" if key == "pin" else "",
                state="disabled" if key == "mailbox" and mailbox is not None else "normal",
            ).grid(row=row, column=1, sticky="ew", padx=6, pady=5)
            ttk.Button(
                body,
                text="?",
                width=3,
                command=lambda title=label, text=explanation:
                    messagebox.showinfo(
                        title,
                        f"{text}\n\nManual location: /etc/asterisk/voicemail.conf, "
                        f"[{self.variables['context'].get()}], "
                        f"{self.variables['mailbox'].get()} => PIN,Name,email.",
                        parent=self.window,
                    ),
            ).grid(row=row, column=2, padx=6, pady=4)
        body.columnconfigure(1, weight=1)

        ttk.Label(
            body,
            text="After creating a mailbox, set the PJSIP endpoint's mailboxes field to mailbox@context for message-waiting notifications.",
            wraplength=460,
        ).grid(row=5, column=0, columnspan=3, sticky="w", padx=6, pady=(8, 12))
        buttons = ttk.Frame(body)
        buttons.grid(row=6, column=0, columnspan=3, sticky="e")
        ttk.Button(buttons, text="Cancel", command=self.window.destroy).pack(side="right", padx=4)
        ttk.Button(buttons, text="Save mailbox", command=self._submit).pack(side="right", padx=4)
        self.window.bind("<Escape>", lambda event: self.window.destroy())

    def _submit(self):
        values = {key: variable.get().strip() for key, variable in self.variables.items()}
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", values["context"]):
            messagebox.showerror("Invalid context", "Use letters, numbers, dots, underscores, and hyphens.", parent=self.window)
            return
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", values["mailbox"]):
            messagebox.showerror("Invalid mailbox", "Use letters, numbers, dots, underscores, and hyphens.", parent=self.window)
            return
        if not values["pin"] or not values["pin"].isdigit():
            messagebox.showerror("Invalid PIN", "Enter a non-empty numeric voicemail PIN.", parent=self.window)
            return
        if any("," in values[key] or "\n" in values[key] or "\r" in values[key] for key in values):
            messagebox.showerror("Invalid mailbox value", "Values cannot contain commas or line breaks.", parent=self.window)
            return
        if self.on_save(self.context, self.mailbox, values, self.extra_fields) is False:
            return
        self.window.destroy()


class AsteriskManager:
    def __init__(self, root):
        self.root = root
        self.root.title("Asterisk configuration manager")
        self.root.geometry("1000x750")
        self.root.configure(bg=CURRENT_THEME['bg_dark'])
        
        self.ip = tk.StringVar(value=get_default_gateway())
        self.user = tk.StringVar(value="root")
        self.password = tk.StringVar()
        self.config_name = tk.StringVar(value="pjsip.conf")
        self._active_config_name = "pjsip.conf"
        self.loaded_configs = set()
        self.config_contents = {}
        self.original_configs = {}
        self.config_load_errors = {}
        self.blocks = []
        self._blocks_config_name = None
        self._last_parsed_text = ""  # Performance optimization
        self._source_sections = []
        self._baseline_group_fields = {}
        self.feature_form_baseline = {}
        self.parking_form_baseline = {}
        self.operation_in_progress = False
        self._ui_queue = queue.Queue()
        
        self._setup_style()
        self._build_ui()
        self._set_configuration_editing_enabled(True)
        self.notebook.select(self.extension_tab)
        self._refresh_extension_list()
        self.password_entry.focus_set()
        self.root.after(50, self._process_ui_queue)

    def _setup_style(self):
        style = ttk.Style()
        style.theme_use('clam')
        self._apply_ttk_theme()
        
    def _apply_ttk_theme(self):
        style = ttk.Style()
        style.configure('.', background=CURRENT_THEME['bg_dark'], foreground=CURRENT_THEME['text'],
                        fieldbackground=CURRENT_THEME['bg_input'])
        style.configure('TFrame', background=CURRENT_THEME['bg_dark'])
        style.configure('TLabel', background=CURRENT_THEME['bg_dark'], foreground=CURRENT_THEME['text'])
        style.configure('TEntry', fieldbackground=CURRENT_THEME['bg_input'], foreground=CURRENT_THEME['text'],
                        padding=5)
        style.configure('TCombobox', fieldbackground=CURRENT_THEME['bg_input'],
                        foreground=CURRENT_THEME['text'], padding=4)
        style.configure('Changed.TEntry', fieldbackground=CURRENT_THEME['bg_input'],
                        foreground=CURRENT_THEME['error'], padding=5)
        style.configure('Changed.TCombobox', fieldbackground=CURRENT_THEME['bg_input'],
                        foreground=CURRENT_THEME['error'], padding=4)
        style.configure('Changed.TLabel', background=CURRENT_THEME['bg_dark'],
                        foreground=CURRENT_THEME['error'])
        style.configure('TLabelframe', background=CURRENT_THEME['bg_dark'])
        style.configure('TLabelframe.Label', background=CURRENT_THEME['bg_dark'],
                        foreground=CURRENT_THEME['text'])
        
        style.configure('TNotebook', background=CURRENT_THEME['bg_dark'], borderwidth=0)
        style.configure('TNotebook.Tab', background=CURRENT_THEME['bg_card'], foreground=CURRENT_THEME['text_dim'],
                        padding=[14, 8], font=('TkDefaultFont', 10))
        style.map('TNotebook.Tab',
                  background=[('selected', CURRENT_THEME['accent'])],
                  foreground=[('selected', '#ffffff')])
        
        style.configure('TButton', background=CURRENT_THEME['accent'], foreground='white',
                        font=('TkDefaultFont', 10, 'bold'), padding=[12, 6])
        style.configure('SelectedFile.TButton', background=CURRENT_THEME['text_dim'],
                        foreground='#ffffff', font=('TkDefaultFont', 10, 'bold'),
                        padding=[12, 6])
        style.map('TButton', background=[('active', CURRENT_THEME['accent_hover'])],
                  foreground=[('disabled', CURRENT_THEME['text_dim'])])
        style.configure('Treeview', background=CURRENT_THEME['bg_input'],
                        fieldbackground=CURRENT_THEME['bg_input'],
                        foreground=CURRENT_THEME['text'], rowheight=26)
        style.configure('Treeview.Heading', background=CURRENT_THEME['bg_card'],
                        foreground=CURRENT_THEME['text'], font=('TkDefaultFont', 9, 'bold'))
        style.map('Treeview', background=[('selected', CURRENT_THEME['accent'])],
                  foreground=[('selected', '#ffffff')])

    def _build_ui(self):
        # === Header ===
        self.header = tk.Frame(self.root, bg=CURRENT_THEME['bg_card'], height=70)
        self.header.pack(fill=tk.X)
        self.header.pack_propagate(False)
        
        # Accent line at top
        self.accent_line = tk.Frame(self.header, bg=CURRENT_THEME['accent'], height=3)
        self.accent_line.pack(fill=tk.X)
        
        title_frame = tk.Frame(self.header, bg=CURRENT_THEME['bg_card'])
        title_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=15)
        
        self.title_lbl = tk.Label(title_frame, text="Asterisk configuration manager",
                 font=('TkDefaultFont', 16, 'bold'),
                 bg=CURRENT_THEME['bg_card'], fg=CURRENT_THEME['text'])
        self.title_lbl.pack(side=tk.LEFT)
        
        self.subtitle_lbl = tk.Label(title_frame, text="Router  •  pjsip.conf",
                 font=('TkDefaultFont', 10),
                 bg=CURRENT_THEME['bg_card'], fg=CURRENT_THEME['text_dim'])
        self.subtitle_lbl.pack(side=tk.LEFT, padx=15)
        
        # === Connection Bar ===
        self.conn_bar = tk.Frame(self.root, bg=CURRENT_THEME['bg_dark'])
        self.conn_bar.pack(fill=tk.X, padx=20, pady=(15, 5))
        
        fields = [
            ("Router IP:", self.ip, 15),
            ("User:", self.user, 10),
            ("Password:", self.password, 15),
        ]
        
        self.conn_widgets = []
        for label_text, var, width in fields:
            lbl = tk.Label(self.conn_bar, text=label_text, font=('TkDefaultFont', 9),
                     bg=CURRENT_THEME['bg_dark'], fg=CURRENT_THEME['text_dim'])
            lbl.pack(side=tk.LEFT, padx=(10, 5))
            
            show = "*" if "assword" in label_text else ""
            entry = tk.Entry(self.conn_bar, textvariable=var, width=width, show=show,
                     font=('TkFixedFont', 10), bg=CURRENT_THEME['bg_input'], fg=CURRENT_THEME['text'],
                     insertbackground=CURRENT_THEME['text'], highlightbackground=CURRENT_THEME['border'],
                     highlightthickness=1, relief=tk.FLAT)
            entry.pack(side=tk.LEFT, padx=(0, 10))
            
            # Bind Enter key on password field
            if "assword" in label_text:
                entry.bind(
                    "<Return>",
                    lambda _event: self._discard_and_reload()
                    if self.loaded_configs else self._load_file(),
                )
                self.password_entry = entry
            
            self.conn_widgets.append((lbl, entry))
        
        # === Action Buttons ===
        self.action_bar = tk.Frame(self.root, bg=CURRENT_THEME['bg_dark'])
        self.action_bar.pack(fill=tk.X, padx=20, pady=5)

        self.load_btn = ttk.Button(self.action_bar, text="Load configuration", command=self._load_file)
        self.load_btn.pack(side=tk.LEFT, padx=(10, 5))
        self.discard_btn = ttk.Button(
            self.action_bar,
            text="Discard & reload",
            command=self._discard_and_reload,
            state=tk.DISABLED,
        )
        self.discard_btn.pack(side=tk.LEFT, padx=5)
        self.check_btn = ttk.Button(
            self.action_bar,
            text="Check configuration",
            command=self._check_configuration,
            state=tk.DISABLED,
        )
        self.check_btn.pack(side=tk.LEFT, padx=5)
        self.save_btn = ttk.Button(
            self.action_bar,
            text="Save & reload",
            command=self._save_file,
            state=tk.DISABLED,
        )
        self.save_btn.pack(side=tk.LEFT, padx=5)
        
        self.status = tk.Label(self.action_bar, text="● Ready", font=('TkDefaultFont', 10),
                               bg=CURRENT_THEME['bg_dark'], fg=CURRENT_THEME['success'])
        self.status.pack(side=tk.RIGHT, padx=10)
        
        # === Notebook ===
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)
        self.notebook.bind("<<NotebookTabChanged>>", self.on_tab_change)

        self.extension_tab = ttk.Frame(self.notebook, padding=16)
        self.notebook.add(self.extension_tab, text="Extensions")
        self._build_extension_tab()

        self.features_tab = ttk.Frame(self.notebook, padding=16)
        self.notebook.add(self.features_tab, text="Common features")
        self._build_features_tab()
        
        # Text Tab
        self.text_tab = tk.Frame(self.notebook, bg=CURRENT_THEME['bg_dark'])
        self.notebook.add(self.text_tab, text="Advanced text")
        self.advanced_file_bar = ttk.Frame(self.text_tab, padding=(8, 6))
        self.advanced_file_bar.pack(fill="x")
        self.advanced_file_buttons = {}
        for config_name in CONFIG_PATHS:
            button = ttk.Button(
                self.advanced_file_bar,
                text=config_name,
                command=lambda name=config_name: self._open_config_in_text(name),
            )
            button.pack(side="left", padx=3)
            self.advanced_file_buttons[config_name] = button
        text_area = ttk.Frame(self.text_tab)
        text_area.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        text_area.rowconfigure(0, weight=1)
        text_area.columnconfigure(0, weight=1)
        self.text_editor = tk.Text(
            text_area,
            wrap=tk.NONE,
            font=("TkFixedFont", 11),
            bg=CURRENT_THEME["bg_input"],
            fg=CURRENT_THEME["text"],
            insertbackground=CURRENT_THEME["text"],
            highlightbackground=CURRENT_THEME["border"],
            highlightthickness=1,
            relief=tk.FLAT,
            padx=12,
            pady=12,
        )
        text_vertical = ttk.Scrollbar(
            text_area, orient="vertical", command=self.text_editor.yview
        )
        text_horizontal = ttk.Scrollbar(
            text_area, orient="horizontal", command=self.text_editor.xview
        )
        self.text_editor.configure(
            yscrollcommand=text_vertical.set,
            xscrollcommand=text_horizontal.set,
        )
        self.text_editor.grid(row=0, column=0, sticky="nsew")
        text_vertical.grid(row=0, column=1, sticky="ns")
        text_horizontal.grid(row=1, column=0, sticky="ew")
        
        # Hidden data view used by the loss-preserving PJSIP block serializer.
        self.blocks_tab = tk.Frame(self.root, bg=CURRENT_THEME['bg_dark'])
        
        self.canvas = tk.Canvas(self.blocks_tab, bg=CURRENT_THEME['bg_dark'],
                                highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self.blocks_tab, orient="vertical", command=self.canvas.yview)
        self.scrollable_frame = tk.Frame(self.canvas, bg=CURRENT_THEME['bg_dark'])
        
        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )
        self.canvas_window = self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")
        
        self.canvas.bind('<Configure>', self._on_canvas_resize)
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind_all("<Button-4>", self._on_mousewheel)
        self.canvas.bind_all("<Button-5>", self._on_mousewheel)
        
        # === Status Bar ===
        self.status_bar = tk.Frame(self.root, bg=CURRENT_THEME['bg_card'], height=28)
        self.status_bar.pack(fill=tk.X, side=tk.BOTTOM)
        self.status_bar_lbl = tk.Label(self.status_bar, text="OpenSSH  •  Changes stay in memory  •  Remote backup on save",
                 font=('TkDefaultFont', 9), bg=CURRENT_THEME['bg_card'], fg=CURRENT_THEME['text_dim'],
                 anchor='w')
        self.status_bar_lbl.pack(side=tk.LEFT, padx=10, fill=tk.Y)
        self._refresh_advanced_file_buttons()

    def _build_extension_tab(self):
        ttk.Label(
            self.extension_tab,
            text="Local extensions",
            font=("TkDefaultFont", 16, "bold"),
        ).pack(anchor="w")
        ttk.Label(
            self.extension_tab,
            text="Manage a phone's PJSIP endpoint, login, registration, audio, and pickup settings together.",
        ).pack(anchor="w", pady=(2, 12))

        actions = ttk.Frame(self.extension_tab)
        actions.pack(fill="x", pady=(0, 8))
        self.extension_add_btn = ttk.Button(actions, text="Add", command=self._add_extension)
        self.extension_add_btn.pack(side="left", padx=(0, 6))
        self.extension_edit_btn = ttk.Button(actions, text="Edit", command=self._edit_selected_extension)
        self.extension_edit_btn.pack(side="left", padx=6)
        self.extension_duplicate_btn = ttk.Button(actions, text="Duplicate", command=self._duplicate_selected_extension)
        self.extension_duplicate_btn.pack(side="left", padx=6)
        self.extension_remove_btn = ttk.Button(actions, text="Remove", command=self._remove_selected_extension)
        self.extension_remove_btn.pack(side="left", padx=6)
        ttk.Button(
            actions,
            text="?",
            width=3,
            command=lambda: messagebox.showinfo(
                "Local extension setup",
                "Each phone normally has an endpoint, an authentication object, and an AOR in pjsip.conf. "
                "Its context and dialable routes are in extensions.conf. Voicemail mailboxes are in "
                "voicemail.conf. The help buttons in Add/Edit show the exact option and file.",
                parent=self.root,
            ),
        ).pack(side="right")
        self.extension_filter = tk.StringVar()
        ttk.Label(actions, text="Filter").pack(side="right", padx=(8, 4))
        ttk.Entry(actions, textvariable=self.extension_filter, width=22).pack(side="right")
        self.extension_filter.trace_add("write", lambda *_args: self._refresh_extension_list())

        columns = ("username", "context", "codecs", "contacts", "mailbox")
        self.extension_tree = ttk.Treeview(
            self.extension_tab,
            columns=columns,
            show="tree headings",
            selectmode="browse",
            height=16,
        )
        self.extension_tree.heading("#0", text="Extension")
        for column, heading in (
            ("username", "SIP username"),
            ("context", "Dialplan context"),
            ("codecs", "Audio codecs"),
            ("contacts", "Registrations"),
            ("mailbox", "Voicemail mailbox"),
        ):
            self.extension_tree.heading(column, text=heading)
        self.extension_tree.column("#0", width=105, stretch=False)
        self.extension_tree.column("username", width=130)
        self.extension_tree.column("context", width=160)
        self.extension_tree.column("codecs", width=160)
        self.extension_tree.column("contacts", width=100, stretch=False)
        self.extension_tree.column("mailbox", width=160)
        scrollbar = ttk.Scrollbar(
            self.extension_tab, orient="vertical", command=self.extension_tree.yview
        )
        self.extension_tree.configure(yscrollcommand=scrollbar.set)
        self.extension_tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="left", fill="y")
        self.extension_tree.bind("<<TreeviewSelect>>", self._extension_selection_changed)
        self.extension_tree.bind("<Double-1>", lambda event: self._edit_selected_extension())
        self.extension_status = ttk.Label(self.extension_tab, text="")
        self.extension_status.pack(anchor="w", side="bottom", pady=(8, 0))
        self._set_extension_actions(False)

    def _build_features_tab(self):
        self.features_canvas = tk.Canvas(
            self.features_tab,
            bg=CURRENT_THEME["bg_dark"],
            highlightthickness=0,
        )
        self.features_scrollbar = ttk.Scrollbar(
            self.features_tab,
            orient="vertical",
            command=self.features_canvas.yview,
        )
        self.features_canvas.configure(yscrollcommand=self.features_scrollbar.set)
        self.features_canvas.pack(side="left", fill="both", expand=True)
        self.features_scrollbar.pack(side="right", fill="y")
        self.feature_content = ttk.Frame(self.features_canvas, padding=8)
        self.features_window = self.features_canvas.create_window(
            (0, 0), window=self.feature_content, anchor="nw"
        )
        self.feature_content.bind(
            "<Configure>",
            lambda event: self.features_canvas.configure(
                scrollregion=self.features_canvas.bbox("all")
            ),
        )
        self.features_canvas.bind(
            "<Configure>",
            lambda event: self.features_canvas.itemconfigure(
                self.features_window, width=event.width
            ),
        )
        ttk.Label(
            self.feature_content,
            text="Common call features",
            font=("TkDefaultFont", 16, "bold"),
        ).pack(anchor="w")
        ttk.Label(
            self.feature_content,
            text="Configure call transfer and pickup codes in features.conf. Parking settings are separate.",
            wraplength=850,
        ).pack(anchor="w", pady=(2, 8))
        controls = ttk.Frame(self.feature_content)
        controls.pack(fill="x", pady=(0, 10))
        self.feature_status = ttk.Label(
            controls,
            text="Feature settings load with the configuration and are included when you save.",
        )
        self.feature_status.pack(side="left")

        self.feature_vars = {}
        self.feature_widgets = {}
        self.feature_fields = {
            "general": (
                ("pickupexten", "Pickup code", "*8", "Code used to pick up a ringing phone. Pickup groups and dialplan support must also be configured."),
                ("transferdigittimeout", "Transfer digit timeout", "3", "Seconds to wait for digits during attended/blind transfer feature codes."),
                ("featuredigittimeout", "Feature digit timeout (ms)", "1000", "Maximum delay between digits in a multi-digit feature code."),
            ),
            "featuremap": (
                ("blindxfer", "Blind transfer code", "#1", "Feature code for a blind transfer. The dialplan's Dial() call must permit transfer with T/t."),
                ("atxfer", "Attended transfer code", "*2", "Feature code for an attended transfer. The dialplan's Dial() call must permit transfer with T/t."),
                ("disconnect", "Disconnect code", "*0", "Feature code to disconnect a call leg."),
                ("parkcall", "Park call code", "#72", "Feature code used to park a call. Parking is configured in res_parking.conf, and Dial() must permit parking with K/k."),
                ("automixmon", "Call recording toggle", "*3", "Feature code to toggle MixMonitor recording when supported. Dial() must permit recording with X/x."),
            ),
        }
        for section, fields in self.feature_fields.items():
            group = ttk.LabelFrame(self.feature_content, text=f"[{section}]", padding=8)
            group.pack(fill="x", pady=6)
            group.columnconfigure(1, weight=1)
            for row, (option, label, default, explanation) in enumerate(fields):
                label_widget = ttk.Label(group, text=label)
                label_widget.grid(row=row, column=0, sticky="w", padx=6, pady=4)
                variable = tk.StringVar(value=default)
                key = (section, option)
                self.feature_vars[key] = variable
                entry = ttk.Entry(group, textvariable=variable)
                entry.grid(
                    row=row, column=1, sticky="ew", padx=6, pady=4
                )
                self.feature_widgets[key] = (label_widget, entry)
                variable.trace_add(
                    "write",
                    lambda *_args: self._update_common_form_markers(),
                )
                ttk.Button(
                    group,
                    text="?",
                    width=3,
                    command=lambda sec=section, opt=option, help_text=explanation:
                        self._show_feature_help(sec, opt, help_text),
                ).grid(row=row, column=2, padx=6, pady=3)

        parking_group = ttk.LabelFrame(
            self.feature_content,
            text="Call parking  •  res_parking.conf [default]",
            padding=8,
        )
        parking_group.pack(fill="x", pady=(12, 4))
        parking_group.columnconfigure(1, weight=1)
        self.parking_fields = (
            ("parkext", "Parking extension", "700", "Extension used to park a call. Parking needs a valid parking context in extensions.conf."),
            ("parkpos", "Parking slots", "701-720", "Numeric range of parking slots generated for this parking lot."),
            ("context", "Parking context", "parkedcalls", "Dialplan context where parked-call extensions are created."),
            ("parkingtime", "Timeout (seconds)", "45", "Time before an unattended parked call times out."),
            ("comebacktoorigin", "Return to caller", "yes", "Return a timed-out parked call to the original parker."),
            ("parkedcalltransfers", "Transfer during pickup", "no", "Allow DTMF transfers while picking up a parked call."),
            ("parkedcallreparking", "Re-park during pickup", "no", "Allow a picked-up parked call to be parked again by DTMF."),
            ("parkedcallhangup", "Hang up during pickup", "no", "Allow DTMF hangup while picking up a parked call."),
        )
        self.parking_vars = {}
        self.parking_widgets = {}
        for row, (option, label, default, explanation) in enumerate(self.parking_fields):
            label_widget = ttk.Label(parking_group, text=label)
            label_widget.grid(row=row, column=0, sticky="w", padx=6, pady=4)
            variable = tk.StringVar(value=default)
            self.parking_vars[option] = variable
            parking_choices = {
                "comebacktoorigin": ("yes", "no"),
                "parkedcalltransfers": ("no", "caller", "callee", "both"),
                "parkedcallreparking": ("no", "caller", "callee", "both"),
                "parkedcallhangup": ("no", "caller", "callee", "both"),
            }
            if option in parking_choices:
                widget = ttk.Combobox(
                    parking_group,
                    textvariable=variable,
                    values=parking_choices[option],
                    state="readonly",
                )
            else:
                widget = ttk.Entry(parking_group, textvariable=variable)
            widget.grid(row=row, column=1, sticky="ew", padx=6, pady=4)
            self.parking_widgets[option] = (label_widget, widget)
            variable.trace_add(
                "write",
                lambda *_args: self._update_common_form_markers(),
            )
            ttk.Button(
                parking_group,
                text="?",
                width=3,
                command=lambda opt=option, help_text=explanation:
                    self._show_parking_help(opt, help_text),
            ).grid(row=row, column=2, padx=6, pady=3)
        parking_controls = ttk.Frame(parking_group)
        parking_controls.grid(row=len(self.parking_fields), column=0, columnspan=3, sticky="ew", pady=(6, 0))
        self.parking_status = ttk.Label(
            parking_controls,
            text="Parking settings load with the configuration and are included when you save.",
        )
        self.parking_status.pack(side="left", padx=8)

        voicemail_group = ttk.LabelFrame(
            self.feature_content,
            text="Voicemail mailboxes  •  voicemail.conf",
            padding=8,
        )
        voicemail_group.pack(fill="both", expand=True, pady=(8, 4))
        voicemail_actions = ttk.Frame(voicemail_group)
        voicemail_actions.pack(fill="x", pady=(0, 6))
        self.voicemail_add_btn = ttk.Button(
            voicemail_actions, text="Add", command=self._add_voicemail_mailbox
        )
        self.voicemail_add_btn.pack(side="left", padx=6)
        self.voicemail_edit_btn = ttk.Button(
            voicemail_actions, text="Edit", command=self._edit_voicemail_mailbox
        )
        self.voicemail_edit_btn.pack(side="left", padx=6)
        self.voicemail_remove_btn = ttk.Button(
            voicemail_actions, text="Remove", command=self._remove_voicemail_mailbox
        )
        self.voicemail_remove_btn.pack(side="left", padx=6)
        ttk.Button(
            voicemail_actions,
            text="Open voicemail text",
            command=lambda: self._open_config_in_text("voicemail.conf"),
        ).pack(side="right")
        columns = ("mailbox", "context", "name", "email")
        self.voicemail_tree = ttk.Treeview(
            voicemail_group, columns=columns, show="headings", height=5, selectmode="browse"
        )
        for column, heading in (
            ("mailbox", "Mailbox"),
            ("context", "Context"),
            ("name", "Display name"),
            ("email", "Email"),
        ):
            self.voicemail_tree.heading(column, text=heading)
        self.voicemail_tree.column("mailbox", width=90, stretch=False)
        self.voicemail_tree.column("context", width=120, stretch=False)
        self.voicemail_tree.column("name", width=180)
        self.voicemail_tree.column("email", width=240)
        self.voicemail_tree.pack(fill="both", expand=True)
        self.voicemail_tree.bind("<<TreeviewSelect>>", self._voicemail_selection_changed)
        self.voicemail_tree.bind("<Double-1>", lambda event: self._edit_voicemail_mailbox())
        self.voicemail_status = ttk.Label(
            voicemail_group,
            text="Mailbox changes are included when you save the configuration.",
        )
        self.voicemail_status.pack(anchor="w", pady=(6, 0))

        dialplan_controls = ttk.Frame(self.feature_content)
        dialplan_controls.pack(fill="x", pady=(6, 0))
        ttk.Label(
            dialplan_controls,
            text="Dialplan contexts and routes live in extensions.conf.",
        ).pack(side="left")
        ttk.Button(
            dialplan_controls,
            text="Open dialplan (advanced text)",
            command=self._open_dialplan_config,
        ).pack(side="right")
        self._voicemail_selection_changed()
    def _show_feature_help(self, section, option, explanation):
        messagebox.showinfo(
            f"About {option}",
            f"{explanation}\n\nManual location: /etc/asterisk/features.conf, "
            f"[{section}], {option}. Check extensions.conf for required dialplan contexts.",
            parent=self.root,
        )

    def _show_parking_help(self, option, explanation):
        messagebox.showinfo(
            f"About {option}",
            f"{explanation}\n\nManual location: /etc/asterisk/res_parking.conf, "
            f"[default], {option}. Parking contexts/extensions must also exist in extensions.conf.",
            parent=self.root,
        )

    def _open_config_in_text(self, config_name):
        if config_name not in self.loaded_configs:
            messagebox.showwarning(
                "Configuration unavailable",
                f"{config_name} could not be loaded from the router. See the load warnings.",
                parent=self.root,
            )
            return
        self.notebook.select(self.text_tab)
        self.config_name.set(config_name)
        self._switch_config()

    def _open_dialplan_config(self):
        self._open_config_in_text("extensions.conf")

    def _refresh_voicemail_list(self):
        if not hasattr(self, "voicemail_tree"):
            return
        self.voicemail_tree.delete(*self.voicemail_tree.get_children())
        self.voicemail_items = {}
        if "voicemail.conf" not in self.loaded_configs:
            self.voicemail_status.config(text="voicemail.conf is unavailable; mailbox management is disabled.")
            self._voicemail_selection_changed()
            return
        content = (
            self._editor_content_for_active()
            if self._active_config_name == "voicemail.conf"
            else self.config_contents.get("voicemail.conf", "")
        )
        data = self._parse_pjsip(content)
        original_data = self._parse_pjsip(self.original_configs.get("voicemail.conf", ""))
        self.voicemail_tree.tag_configure("modified", foreground=CURRENT_THEME["error"])
        index = 0
        modified_any = False
        for context, groups in data.items():
            if context.casefold() in ("general", "zonemessages"):
                continue
            for mailbox, value in groups.get("settings", {}).items():
                parts = [part.strip() for part in value.split(",")]
                details = tuple(parts + [""] * max(0, 3 - len(parts)))
                item_id = f"mailbox-{index}"
                index += 1
                modified = value != original_data.get(context, {}).get("settings", {}).get(mailbox)
                modified_any = modified_any or modified
                self.voicemail_items[item_id] = (
                    context,
                    mailbox,
                    details[0],
                    details[1],
                    details[2],
                    tuple(parts[3:]),
                )
                self.voicemail_tree.insert(
                    "",
                    "end",
                    iid=item_id,
                    values=(mailbox, context, details[1], details[2]),
                    tags=("modified",) if modified else (),
                )
        self.voicemail_status.config(text=f"{index} mailbox(es) shown from voicemail.conf.")
        self._voicemail_selection_changed()
        if modified_any:
            self._update_common_form_markers()

    def _voicemail_selection_changed(self, event=None):
        enabled = (
            "voicemail.conf" in self.loaded_configs
            and bool(getattr(self, "voicemail_tree", None))
        )
        self.voicemail_add_btn.config(state=tk.NORMAL if enabled else tk.DISABLED)
        selected = bool(self.voicemail_tree.selection()) if enabled else False
        self.voicemail_edit_btn.config(state=tk.NORMAL if selected else tk.DISABLED)
        self.voicemail_remove_btn.config(state=tk.NORMAL if selected else tk.DISABLED)

    def _selected_voicemail_mailbox(self):
        selected = self.voicemail_tree.selection()
        if not selected:
            return None
        return self.voicemail_items.get(selected[0])

    def _add_voicemail_mailbox(self):
        if "voicemail.conf" not in self.loaded_configs:
            messagebox.showwarning(
                "Voicemail configuration unavailable",
                "voicemail.conf was not loaded from the router, so a mailbox cannot be added.",
                parent=self.root,
            )
            return
        VoicemailMailboxDialog(
            self,
            "default",
            None,
            None,
            self._save_voicemail_mailbox,
        )

    def _edit_voicemail_mailbox(self):
        item = self._selected_voicemail_mailbox()
        if item is None:
            return
        context, mailbox, pin, name, email, extra = item
        VoicemailMailboxDialog(
            self,
            context,
            mailbox,
            (pin, name, email) + extra,
            self._save_voicemail_mailbox,
        )

    def _remove_voicemail_mailbox(self):
        item = self._selected_voicemail_mailbox()
        if item is None:
            return
        context, mailbox = item[:2]
        if not messagebox.askyesno(
            "Remove voicemail mailbox",
            f"Remove mailbox [{mailbox}] from voicemail context [{context}]?",
            parent=self.root,
        ):
            return
        content = (
            self._editor_content_for_active()
            if self._active_config_name == "voicemail.conf"
            else self.config_contents["voicemail.conf"]
        )
        updated = self._serialize_option_updates(content, {context: {mailbox: ""}})
        self._apply_voicemail_content(updated)

    def _save_voicemail_mailbox(self, old_context, old_mailbox, values, extra):
        content = (
            self._editor_content_for_active()
            if self._active_config_name == "voicemail.conf"
            else self.config_contents["voicemail.conf"]
        )
        data = self._parse_pjsip(content)
        is_rename = old_mailbox is not None and (
            old_context != values["context"] or old_mailbox != values["mailbox"]
        )
        mailbox_exists = (
            values["mailbox"] in data.get(values["context"], {}).get("settings", {})
        )
        if mailbox_exists and (old_mailbox is None or is_rename):
            messagebox.showerror(
                "Mailbox already exists",
                f"Mailbox [{values['mailbox']}] already exists in [{values['context']}].",
                parent=self.root,
            )
            return False
        encoded_fields = [values["pin"], values["name"], values["email"]] + list(extra)
        encoded = ",".join(encoded_fields)
        if not extra:
            encoded = encoded.rstrip(",")
        updates = {}
        if old_mailbox is not None and is_rename:
            updates.setdefault(old_context, {})[old_mailbox] = ""
        updates.setdefault(values["context"], {})[values["mailbox"]] = encoded
        updated = self._serialize_option_updates(content, updates)
        self._apply_voicemail_content(updated)
        return True

    def _apply_voicemail_content(self, content):
        self.config_contents["voicemail.conf"] = content
        self.loaded_configs.add("voicemail.conf")
        if self._active_config_name == "voicemail.conf":
            self.text_editor.delete(1.0, tk.END)
            self.text_editor.insert(tk.END, content)
            self._last_parsed_text = self.text_editor.get(1.0, tk.END)
            self._parse_to_blocks(content)
        if hasattr(self, "voicemail_tree"):
            self._refresh_voicemail_list()
            self._update_common_form_markers()
        self.voicemail_status.config(text="Mailbox changes are in memory. Save & Reload to update Asterisk.")

    def _set_extension_actions(self, enabled):
        self.extension_add_btn.config(state=tk.NORMAL if enabled else tk.DISABLED)
        self._extension_selection_changed()

    def _extension_selection_changed(self, event=None):
        has_selection = bool(self.extension_tree.selection())
        pjsip_loaded = "pjsip.conf" in self.loaded_configs
        state = tk.NORMAL if has_selection and pjsip_loaded else tk.DISABLED
        self.extension_edit_btn.config(state=state)
        self.extension_duplicate_btn.config(state=state)
        self.extension_remove_btn.config(state=state)

    def _refresh_extension_list(self):
        if not hasattr(self, "extension_tree"):
            return
        self.extension_tree.delete(*self.extension_tree.get_children())
        if "pjsip.conf" not in self.loaded_configs:
            self.extension_status.config(text="Load the configuration from the router to manage extensions.")
            self._set_extension_actions(False)
            self.notebook.tab(self.extension_tab, text="Extensions")
            return
        self._set_extension_actions(True)
        data = self._current_pjsip_data()
        baseline = self._parse_pjsip(self.original_configs.get("pjsip.conf", ""))
        self.extension_tree.tag_configure(
            "modified",
            foreground=CURRENT_THEME["error"],
        )
        count = 0
        modified_any = not self._config_text_is_same(
            self.config_contents.get("pjsip.conf", ""),
            self.original_configs.get("pjsip.conf", ""),
        )
        for name, groups in data.items():
            endpoint = groups.get("endpoint")
            if endpoint is None:
                continue
            modified = self._extension_is_modified(name, groups, data, baseline)
            modified_any = modified_any or modified
            auth_name = ExtensionEditorDialog._first_reference(endpoint.get("auth", ""))
            aor_name = ExtensionEditorDialog._first_reference(endpoint.get("aors", ""))
            username = data.get(auth_name, {}).get("auth", {}).get("username", "")
            contacts = data.get(aor_name, {}).get("aor", {}).get("max_contacts", "")
            mailbox = endpoint.get("mailboxes", "")
            filter_text = self.extension_filter.get().strip().casefold()
            searchable = " ".join(
                (name, username, endpoint.get("context", ""), endpoint.get("allow", ""), mailbox)
            ).casefold()
            if filter_text and filter_text not in searchable:
                continue
            self.extension_tree.insert(
                "",
                "end",
                iid=name,
                text=name,
                tags=("modified",) if modified else (),
                values=(
                    username,
                    endpoint.get("context", ""),
                    endpoint.get("allow", ""),
                    contacts,
                    mailbox,
                ),
            )
            count += 1
        self.notebook.tab(
            self.extension_tab,
            text="Extensions *" if modified_any else "Extensions",
        )
        self.extension_status.config(text=f"{count} endpoint(s) shown from pjsip.conf.")
        self._extension_selection_changed()

    @staticmethod
    def _extension_is_modified(name, groups, current_data, baseline):
        if groups != baseline.get(name, {}):
            return True
        endpoint = groups.get("endpoint", {})
        for option, kind in (("auth", "auth"), ("aors", "aor")):
            for linked_name in endpoint.get(option, "").split(","):
                linked_name = linked_name.strip()
                if not linked_name:
                    continue
                current_linked = current_data.get(linked_name, {}).get(kind, {})
                original_linked = baseline.get(linked_name, {}).get(kind, {})
                if current_linked != original_linked:
                    return True
        return False

    def _on_canvas_resize(self, event):
        self.canvas.itemconfig(self.canvas_window, width=event.width)

    def _on_mousewheel(self, event):
        target = None
        widget = event.widget
        while widget is not None:
            if widget == self.features_tab:
                target = self.features_canvas
                break
            if widget == self.blocks_tab:
                target = self.canvas
                break
            widget = getattr(widget, "master", None)
        if target is None:
            return
        if event.num == 4:
            target.yview_scroll(-1, "units")
        elif event.num == 5:
            target.yview_scroll(1, "units")
        else:
            target.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def update_scroll_region(self):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _process_ui_queue(self):
        while True:
            try:
                callback = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            callback()
        self.root.after(50, self._process_ui_queue)

    def on_tab_change(self, event):
        current_tab = self.notebook.select()
        if current_tab == str(self.text_tab):
            if (
                self._active_config_name == "pjsip.conf"
                and self._blocks_config_name == "pjsip.conf"
            ):
                self.text_editor.delete(1.0, tk.END)
                self.text_editor.insert(tk.END, self._serialize_blocks())
                self._last_parsed_text = self.text_editor.get(1.0, tk.END)
        elif current_tab == str(self.extension_tab):
            if (
                self._active_config_name == "pjsip.conf"
                and (
                    self._blocks_config_name != "pjsip.conf"
                    or self.text_editor.get(1.0, tk.END) != self._last_parsed_text
                )
            ):
                current_text = self.text_editor.get(1.0, tk.END)
                self._parse_to_blocks(current_text)
                self._last_parsed_text = current_text
            if self._active_config_name == "pjsip.conf":
                self._sync_blocks_for_current_config()
            self._refresh_extension_list()
        elif current_tab == str(self.features_tab):
            self._sync_blocks_for_current_config()
            self._refresh_feature_form(refresh_values=False)

    def _switch_config(self, event=None):
        current_text = self._editor_content_for_active()
        self.config_contents[self._active_config_name] = current_text

        self._active_config_name = self.config_name.get()
        content = self.config_contents.get(self._active_config_name, "")
        self.text_editor.delete(1.0, tk.END)
        self.text_editor.insert(tk.END, content)
        self._last_parsed_text = content
        self.subtitle_lbl.config(text=f"Router  •  {self._active_config_name}")
        if self._active_config_name != "extensions.conf":
            self._parse_to_blocks(content)
        if self._active_config_name == "extensions.conf" and self.notebook.select() != str(self.text_tab):
            self.notebook.select(self.text_tab)
        if self.notebook.select() == str(self.extension_tab) and self._active_config_name == "pjsip.conf":
            self._refresh_extension_list()
        elif self.notebook.select() == str(self.features_tab):
            self._refresh_feature_form(refresh_values=False)
        self._refresh_advanced_file_buttons()
        self._set_status(
            "Loaded in editor" if self._active_config_name in self.loaded_configs else "Load this file from the router",
            CURRENT_THEME['success'] if self._active_config_name in self.loaded_configs else CURRENT_THEME['warning'],
        )

    def _editor_content_for_active(self):
        selected = self.notebook.select()
        if (
            selected == str(self.extension_tab)
            and self._active_config_name == "pjsip.conf"
            and self._blocks_config_name == "pjsip.conf"
        ):
            return self._serialize_blocks()
        return self.text_editor.get(1.0, tk.END).rstrip("\n")

    def _sync_blocks_for_current_config(self):
        if self._active_config_name == "extensions.conf":
            return
        current_text = self.text_editor.get(1.0, tk.END)
        if (
            self._blocks_config_name != self._active_config_name
            or current_text != self._last_parsed_text
        ):
            self._parse_to_blocks(current_text)
        content = self._serialize_blocks()
        self.text_editor.delete(1.0, tk.END)
        self.text_editor.insert(tk.END, content)
        self._last_parsed_text = self.text_editor.get(1.0, tk.END)
        self.config_contents[self._active_config_name] = content

    def _refresh_feature_form(self, refresh_values=True):
        if not hasattr(self, "feature_vars"):
            return
        if "features.conf" in self.loaded_configs:
            content = (
                self._editor_content_for_active()
                if self._active_config_name == "features.conf"
                else self.config_contents.get("features.conf", "")
            )
            parsed = self._parse_pjsip(content)
            defaults = {
                (section, option): default
                for section, fields in self.feature_fields.items()
                for option, _label, default, _help in fields
            }
            if refresh_values:
                for key, variable in self.feature_vars.items():
                    variable.set(parsed.get(key[0], {}).get("settings", {}).get(key[1], defaults[key]))
                    self.feature_form_baseline[key] = variable.get().strip()
            self.feature_status.config(text="Loaded from features.conf; edits are included with Save & Reload.")
        else:
            self.feature_status.config(text="features.conf is unavailable; these settings cannot be saved.")

        if "res_parking.conf" in self.loaded_configs:
            parking_content = (
                self._editor_content_for_active()
                if self._active_config_name == "res_parking.conf"
                else self.config_contents.get("res_parking.conf", "")
            )
            parking_data = self._parse_pjsip(parking_content)
            parking_values = parking_data.get("default", {}).get("settings", {})
            defaults = {option: default for option, _label, default, _help in self.parking_fields}
            if refresh_values:
                for option, variable in self.parking_vars.items():
                    variable.set(parking_values.get(option, defaults[option]))
                    self.parking_form_baseline[option] = variable.get().strip()
            self.parking_status.config(text="Loaded from res_parking.conf; edits are included with Save & Reload.")
        else:
            self.parking_status.config(text="res_parking.conf is unavailable; parking cannot be saved.")
        self._update_common_form_markers()
        self._refresh_voicemail_list()

    def _update_form_baselines_from_configs(self, config_names):
        if "features.conf" in config_names and "features.conf" in self.loaded_configs:
            data = self._parse_pjsip(self.config_contents["features.conf"])
            defaults = {
                (section, option): default
                for section, fields in self.feature_fields.items()
                for option, _label, default, _help in fields
            }
            self.feature_form_baseline = {
                key: data.get(key[0], {}).get("settings", {}).get(key[1], defaults[key])
                for key in self.feature_vars
            }
        if "res_parking.conf" in config_names and "res_parking.conf" in self.loaded_configs:
            data = self._parse_pjsip(self.config_contents["res_parking.conf"])
            settings = data.get("default", {}).get("settings", {})
            defaults = {
                option: default
                for option, _label, default, _help in self.parking_fields
            }
            self.parking_form_baseline = {
                option: settings.get(option, defaults[option])
                for option in self.parking_vars
            }

    def _update_common_form_markers(self):
        if not hasattr(self, "feature_vars"):
            return
        dirty = False
        for key, variable in self.feature_vars.items():
            changed = variable.get().strip() != self.feature_form_baseline.get(key, variable.get().strip())
            dirty = dirty or changed
            label, widget = self.feature_widgets[key]
            self._set_changed_style(label, widget, changed)
        for option, variable in self.parking_vars.items():
            changed = variable.get().strip() != self.parking_form_baseline.get(option, variable.get().strip())
            dirty = dirty or changed
            label, widget = self.parking_widgets[option]
            self._set_changed_style(label, widget, changed)
        for config_name in ("features.conf", "res_parking.conf", "voicemail.conf"):
            if config_name in self.loaded_configs and not self._config_text_is_same(
                self.config_contents.get(config_name, ""),
                self.original_configs.get(config_name, ""),
            ):
                dirty = True
        self.notebook.tab(
            self.features_tab,
            text="Common features *" if dirty else "Common features",
        )

    @staticmethod
    def _set_changed_style(label, widget, changed):
        if isinstance(widget, ttk.Combobox):
            widget.configure(style="Changed.TCombobox" if changed else "TCombobox")
        else:
            widget.configure(style="Changed.TEntry" if changed else "TEntry")
        label.configure(style="Changed.TLabel" if changed else "TLabel")

    def _refresh_advanced_file_buttons(self):
        if not hasattr(self, "advanced_file_buttons"):
            return
        for config_name, button in self.advanced_file_buttons.items():
            button.config(
                state=tk.NORMAL if config_name in self.loaded_configs else tk.DISABLED,
                style=(
                    "SelectedFile.TButton"
                    if config_name == self._active_config_name
                    else "TButton"
                ),
            )

    def _set_configuration_editing_enabled(self, enabled):
        if enabled:
            self.notebook.state(["!disabled"])
            for key, _variable in self.feature_vars.items():
                self.feature_widgets[key][1].configure(
                    state=(
                        tk.NORMAL
                        if "features.conf" in self.loaded_configs
                        else tk.DISABLED
                    )
                )
            for option, widget_pair in self.parking_widgets.items():
                widget = widget_pair[1]
                widget.configure(
                    state=(
                        ("readonly" if isinstance(widget, ttk.Combobox) else tk.NORMAL)
                        if "res_parking.conf" in self.loaded_configs
                        else tk.DISABLED
                    )
                )
            self.text_editor.configure(
                state=tk.NORMAL if self.loaded_configs else tk.DISABLED
            )
            self.extension_tree.state(["!disabled"])
            self.voicemail_tree.state(["!disabled"])
            self._set_extension_actions("pjsip.conf" in self.loaded_configs)
            self._voicemail_selection_changed()
            self._refresh_advanced_file_buttons()
        else:
            self.notebook.state(["disabled"])
            for _label, widget in self.feature_widgets.values():
                widget.configure(state=tk.DISABLED)
            for _label, widget in self.parking_widgets.values():
                widget.configure(state=tk.DISABLED)
            self.text_editor.configure(state=tk.DISABLED)
            self.extension_tree.state(["disabled"])
            self.voicemail_tree.state(["disabled"])
            for button in (
                self.extension_add_btn,
                self.extension_edit_btn,
                self.extension_duplicate_btn,
                self.extension_remove_btn,
                self.voicemail_add_btn,
                self.voicemail_edit_btn,
                self.voicemail_remove_btn,
            ):
                button.config(state=tk.DISABLED)
            for button in self.advanced_file_buttons.values():
                button.config(state=tk.DISABLED)

    def _stage_feature_forms(self):
        if "features.conf" in self.loaded_configs:
            updates = {}
            for key, variable in self.feature_vars.items():
                value = variable.get().strip()
                if value != self.feature_form_baseline.get(key, value):
                    section, option = key
                    updates.setdefault(section, {})[option] = value
            if updates:
                content = self.config_contents["features.conf"]
                self.config_contents["features.conf"] = self._serialize_option_updates(
                    content, updates
                )

        if "res_parking.conf" in self.loaded_configs:
            updates = {}
            for option, variable in self.parking_vars.items():
                value = variable.get().strip()
                if value != self.parking_form_baseline.get(option, value):
                    updates[option] = value
            if updates:
                values = {
                    option: variable.get().strip()
                    for option, variable in self.parking_vars.items()
                }
                if not values["parkext"].isdigit() or int(values["parkext"]) < 1:
                    raise ValueError("Parking extension must be a positive number.")
                if not values["parkingtime"].isdigit() or int(values["parkingtime"]) < 1:
                    raise ValueError("Parking timeout must be a positive number of seconds.")
                match = re.fullmatch(r"(\d+)(?:-(\d+))?", values["parkpos"])
                if not match or (
                    match.group(2) and int(match.group(1)) > int(match.group(2))
                ):
                    raise ValueError("Parking slots must be a number or an ordered range such as 701-720.")
                if not re.fullmatch(r"[A-Za-z0-9_.-]+", values["context"]):
                    raise ValueError("Parking context must use letters, numbers, dots, underscores, or hyphens.")
                allowed = {
                    "comebacktoorigin": {"yes", "no"},
                    "parkedcalltransfers": {"no", "caller", "callee", "both"},
                    "parkedcallreparking": {"no", "caller", "callee", "both"},
                    "parkedcallhangup": {"no", "caller", "callee", "both"},
                }
                for option, choices in allowed.items():
                    if values[option] not in choices:
                        raise ValueError(f"Unsupported value for parking option {option}.")
                self.config_contents["res_parking.conf"] = self._serialize_option_updates(
                    self.config_contents["res_parking.conf"],
                    {"default": updates},
                )

    @staticmethod
    def _configuration_warnings(configs):
        pjsip_text = configs.get("pjsip.conf", "")
        warnings = AsteriskManager._pjsip_interoperability_warnings(
            pjsip_text,
            configs.get("extensions.conf"),
            configs.get("voicemail.conf"),
        )
        data = AsteriskManager._parse_pjsip(pjsip_text)
        common_codecs = {
            "alaw", "ulaw", "g722", "g7221", "g729", "gsm", "ilbc",
            "opus", "speex", "g726", "g726aal2", "slin", "slin16",
            "siren7", "siren14", "lpc10", "adpcm",
        }
        for name, groups in data.items():
            endpoint = groups.get("endpoint")
            if endpoint is None:
                continue
            if not endpoint.get("context", "").strip():
                warnings.append(f"[{name}] has no dialplan context.")
            if not endpoint.get("allow", "").strip():
                warnings.append(f"[{name}] has no explicitly allowed audio codec.")
            for auth_name in (
                part.strip()
                for part in endpoint.get("auth", "").split(",")
                if part.strip()
            ):
                auth = data.get(auth_name, {}).get("auth", {})
                if auth and auth.get("auth_type", "userpass") == "userpass":
                    missing = [
                        key for key in ("username", "password")
                        if not auth.get(key, "").strip()
                    ]
                    if missing:
                        warnings.append(
                            f"[{name}] authentication [{auth_name}] is missing "
                            + " and ".join(missing)
                            + "."
                        )
            aor_name = ExtensionEditorDialog._first_reference(
                endpoint.get("aors", "")
            )
            aor = data.get(aor_name, {}).get("aor", {})
            if aor:
                try:
                    if int(aor.get("max_contacts", "0")) < 1:
                        raise ValueError
                except ValueError:
                    warnings.append(
                        f"[{name}] AOR [{aor_name}] has no valid positive max_contacts value."
                    )
            codecs = [
                codec.strip().casefold()
                for codec in endpoint.get("allow", "").split(",")
                if codec.strip() and codec.strip().casefold() != "all"
            ]
            if len(codecs) != len(set(codecs)):
                warnings.append(f"[{name}] lists an audio codec more than once.")
            for codec in codecs:
                if codec.lstrip("!") not in common_codecs:
                    warnings.append(
                        f"[{name}] uses uncommon codec '{codec}'; verify Asterisk module and peer support."
                    )

        features_text = configs.get("features.conf")
        if features_text is not None:
            features = AsteriskManager._parse_pjsip(features_text)
            settings = features.get("general", {}).get("settings", {})
            featuremap = features.get("featuremap", {}).get("settings", {})
            codes = [
                value.strip().casefold()
                for value in [settings.get("pickupexten", "")] + list(featuremap.values())
                if value.strip()
            ]
            if len(codes) != len(set(codes)):
                warnings.append("features.conf has duplicate DTMF feature codes.")
            for option, value in settings.items():
                if option not in ("transferdigittimeout", "featuredigittimeout") or not value:
                    continue
                try:
                    timeout = int(value)
                except ValueError:
                    warnings.append(f"features.conf [{option}] is not a number.")
                    continue
                limits = (1, 60) if option == "transferdigittimeout" else (100, 10000)
                if not limits[0] <= timeout <= limits[1]:
                    warnings.append(
                        f"features.conf [{option}]={value} is outside the usual range "
                        f"{limits[0]}-{limits[1]}."
                    )
            for code in codes:
                if not re.fullmatch(r"[\d*#]+", code):
                    warnings.append(
                        f"features.conf has feature code '{code}' with characters outside 0-9, * and #."
                    )

        parking_text = configs.get("res_parking.conf")
        if parking_text is not None:
            parking = AsteriskManager._parse_pjsip(parking_text)
            settings = parking.get("default", {}).get("settings", {})
            if settings:
                parkext = settings.get("parkext", "")
                if parkext and not parkext.isdigit():
                    warnings.append("res_parking.conf [default] parkext is not numeric.")
                parkingtime = settings.get("parkingtime", "")
                if parkingtime:
                    try:
                        if int(parkingtime) < 1:
                            raise ValueError
                    except ValueError:
                        warnings.append(
                            "res_parking.conf [default] parkingtime must be a positive number."
                        )
                parkpos = settings.get("parkpos", "")
                match = re.fullmatch(r"(\d+)(?:-(\d+))?", parkpos)
                if parkpos and (
                    not match or (match.group(2) and int(match.group(1)) > int(match.group(2)))
                ):
                    warnings.append("res_parking.conf [default] parkpos is not a valid ordered number/range.")
                context = settings.get("context", "")
                dialplan = configs.get("extensions.conf")
                if context and dialplan is not None:
                    contexts = {name for name, _ in AsteriskManager._split_sections(dialplan) if name}
                    if context not in contexts:
                        warnings.append(
                            f"Parking context [{context}] is not defined in extensions.conf."
                        )
        return list(dict.fromkeys(warnings))

    def _check_configuration(self):
        if self.operation_in_progress:
            return
        try:
            self._stage_feature_forms()
        except ValueError as exc:
            messagebox.showerror("Cannot check configuration", str(exc), parent=self.root)
            return
        warnings = self._current_configuration_warnings(self.config_contents)
        if warnings:
            message = (
                "Potential issues to review:\n\n"
                + "\n".join(f"• {warning}" for warning in warnings)
            )
            title = "Configuration checks found issues"
        else:
            message = (
                "No obvious conflicts were found in the loaded files. "
                "This check cannot guarantee Asterisk syntax, module availability, or successful reload."
            )
            title = "Configuration checks passed"
        messagebox.showinfo(title, message, parent=self.root)

    def _current_configuration_warnings(self, configs):
        warnings = self._configuration_warnings(configs)
        for config_name, error in self.config_load_errors.items():
            warnings.append(
                f"{config_name} could not be loaded, so settings in that file were not checked."
            )
        return list(dict.fromkeys(warnings))

    def _current_pjsip_data(self):
        if self._active_config_name == "pjsip.conf":
            content = self._editor_content_for_active()
        else:
            content = self.config_contents.get("pjsip.conf", "")
        return self._parse_pjsip(content)

    @staticmethod
    def _parse_pjsip(text):
        extensions = {}
        current_section = None
        current_type = None
        
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith(';') or stripped.startswith('#'):
                continue
            if stripped.startswith('[') and stripped.endswith(']'):
                current_section = stripped[1:-1]
                if current_section not in extensions:
                    extensions[current_section] = {}
                current_type = None
            elif '=' in stripped and current_section is not None:
                key, val = stripped.split('=', 1)
                key, val = key.strip(), val.strip()
                if val.startswith(">"):
                    val = val[1:].strip()
                if key == 'type':
                    current_type = val
                if not current_type:
                    current_type = "settings"
                if current_type not in extensions[current_section]:
                    extensions[current_section][current_type] = {}
                extensions[current_section][current_type][key] = val
        return extensions

    @staticmethod
    def _supported_codec_names(output):
        codecs = set()
        for line in output.splitlines():
            match = re.match(
                r'^\s*(?:\d+|0x[0-9a-f]+)\s+audio\s+([A-Za-z0-9_.-]+)\b',
                line,
                re.IGNORECASE,
            )
            if match:
                codecs.add(match.group(1).lower())
        if not codecs:
            raise ValueError("Asterisk did not report any audio codecs; codec compatibility could not be checked.")
        return codecs

    @staticmethod
    def _validate_codecs(text, supported_codecs):
        unsupported = []
        for section_name, section_text in AsteriskManager._split_sections(text):
            if not section_name:
                continue
            section_type, _ = AsteriskManager._section_type_and_fields(section_text)
            if section_type != "endpoint":
                continue
            for line in section_text.splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith((';', '#')) or '=' not in stripped:
                    continue
                key, value = stripped.split('=', 1)
                if key.strip() != "allow":
                    continue
                for codec in value.split(','):
                    codec = codec.strip()
                    if codec and codec.lower() not in supported_codecs:
                        unsupported.append((section_name, codec))
        if unsupported:
            details = "\n".join(f"{name}: {codec}" for name, codec in unsupported)
            raise ValueError(f"These configured codecs are not available on the Asterisk server:\n{details}")

    @staticmethod
    def _pjsip_interoperability_warnings(text, dialplan_text=None, voicemail_text=None):
        parsed = AsteriskManager._parse_pjsip(text)
        has_includes = re.search(
            r"^\s*#(?:include|tryinclude)\b",
            text,
            re.IGNORECASE | re.MULTILINE,
        ) is not None
        section_types = {
            name: set(groups)
            for name, groups in parsed.items()
        }
        warnings = []
        endpoints = []
        usernames = {}

        for section_name, groups in parsed.items():
            auth = groups.get("auth", {})
            username = auth.get("username", "").strip().casefold()
            if username:
                usernames.setdefault(username, []).append(section_name)

            endpoint = groups.get("endpoint")
            if endpoint is None:
                continue
            endpoints.append((section_name, endpoint))
            for option, required_type in (("auth", "auth"), ("aors", "aor")):
                references = [
                    value.strip()
                    for value in endpoint.get(option, "").split(",")
                    if value.strip()
                ]
                if not references:
                    warnings.append(
                        f"{section_name}: endpoint has no {option} reference."
                    )
                for reference in references:
                    if required_type not in section_types.get(reference, set()):
                        include_note = (
                            " (included files are not checked)"
                            if has_includes else ""
                        )
                        warnings.append(
                            f"{section_name}: {option} references {required_type} "
                            f"section [{reference}] not defined in this file{include_note}."
                        )
            transport = endpoint.get("transport", "").strip()
            if transport and "transport" not in section_types.get(transport, set()):
                include_note = " (included PJSIP files are not checked)" if has_includes else ""
                warnings.append(
                    f"{section_name}: transport [{transport}] is not defined as a transport object{include_note}."
                )

        if dialplan_text is not None:
            dialplan_contexts = {
                name for name, _section in AsteriskManager._split_sections(dialplan_text) if name
            }
            dialplan_has_includes = re.search(
                r"^\s*#(?:include|tryinclude)\b",
                dialplan_text,
                re.IGNORECASE | re.MULTILINE,
            ) is not None
            for section_name, endpoint in endpoints:
                context = endpoint.get("context", "").strip()
                if context and context not in dialplan_contexts:
                    include_note = " (included dialplan files are not checked)" if dialplan_has_includes else ""
                    warnings.append(
                        f"{section_name}: context [{context}] is not defined in extensions.conf{include_note}."
                    )

        if voicemail_text is not None:
            voicemail_data = AsteriskManager._parse_pjsip(voicemail_text)
            voicemail_has_includes = re.search(
                r"^\s*#(?:include|tryinclude)\b",
                voicemail_text,
                re.IGNORECASE | re.MULTILINE,
            ) is not None
            for section_name, endpoint in endpoints:
                for mailbox_ref in endpoint.get("mailboxes", "").split(","):
                    mailbox_ref = mailbox_ref.strip()
                    if not mailbox_ref:
                        continue
                    mailbox_name, separator, context = mailbox_ref.partition("@")
                    context = context if separator else "default"
                    if mailbox_name not in voicemail_data.get(context, {}).get("settings", {}):
                        include_note = " (included voicemail files are not checked)" if voicemail_has_includes else ""
                        warnings.append(
                            f"{section_name}: voicemail mailbox [{mailbox_ref}] was not found in voicemail.conf{include_note}."
                        )

        for username, section_names in usernames.items():
            if len(section_names) > 1:
                warnings.append(
                    f"Authentication username '{username}' is reused by "
                    f"[{'] and ['.join(section_names)}]."
                )

        for index, (left_name, left) in enumerate(endpoints):
            left_codecs = {
                codec.strip().casefold()
                for codec in left.get("allow", "").split(",")
                if codec.strip() and codec.strip().casefold() != "all"
            }
            for right_name, right in endpoints[index + 1:]:
                right_codecs = {
                    codec.strip().casefold()
                    for codec in right.get("allow", "").split(",")
                    if codec.strip() and codec.strip().casefold() != "all"
                }
                if left_codecs and right_codecs and not left_codecs.intersection(right_codecs):
                    warnings.append(
                        f"[{left_name}] and [{right_name}] have no common explicitly "
                        "allowed audio codec."
                    )
                left_encryption = left.get("media_encryption", "").strip().casefold()
                right_encryption = right.get("media_encryption", "").strip().casefold()
                if left_encryption and right_encryption and left_encryption != right_encryption:
                    warnings.append(
                        f"[{left_name}] and [{right_name}] use different media_encryption "
                        f"settings ({left_encryption} / {right_encryption})."
                    )
        return warnings

    def _parse_to_blocks(self, text):
        for block in self.blocks:
            block.shadow.destroy()
        self.blocks.clear()
        
        self._source_sections = self._split_sections(text)
        parsed = self._parse_pjsip(text)
        self._baseline_group_fields = copy.deepcopy(parsed)
        self._blocks_config_name = self._active_config_name
        for ext_name, types in parsed.items():
            block = ExtensionBlock(self.scrollable_frame, ext_name, types, self)
            self.blocks.append(block)
        self.update_scroll_region()

    @staticmethod
    def _split_sections(text):
        sections = []
        current = None
        current_name = None
        preamble = ''
        for line in text.splitlines(keepends=True):
            match = re.match(r'^\s*\[([^\]]+)\]', line)
            if match:
                if current is not None:
                    sections.append((current_name, current))
                current_name = match.group(1).strip()
                current = line
            elif current is None:
                preamble += line
            else:
                current += line
        if current is not None:
            sections.append((current_name, current))
        return ([('', preamble)] if preamble else []) + sections

    @staticmethod
    def _section_type_and_fields(section_text):
        section_type = "settings"
        fields = {}
        for line in section_text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith((';', '#')) or '=' not in stripped:
                continue
            key, value = stripped.split('=', 1)
            key, value = key.strip(), value.strip()
            if value.startswith(">"):
                value = value[1:].strip()
            if key == 'type':
                section_type = value
            fields[key] = value
        return section_type, fields

    @staticmethod
    def _patch_section(section_text, fields, new_fields=(), remove_fields=()):
        lines = section_text.splitlines(keepends=True)
        output = []
        emitted = set()
        remove_fields = set(remove_fields)
        _, original_fields = AsteriskManager._section_type_and_fields(section_text)
        changed_keys = {
            key for key, value in fields.items()
            if key in original_fields and value != original_fields[key]
        }
        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith((';', '#')) or '=' not in stripped:
                output.append(line)
                continue
            key, old_value = stripped.split('=', 1)
            key, old_value = key.strip(), old_value.strip()
            if old_value.startswith(">"):
                old_value = old_value[1:].strip()
            if key not in fields:
                if key in remove_fields:
                    continue
                output.append(line)
                continue
            if key not in changed_keys:
                emitted.add(key)
                output.append(line)
                continue
            if key in emitted:
                continue
            emitted.add(key)
            if fields[key] == old_value:
                output.append(line)
            else:
                indent = line[:len(line) - len(line.lstrip())]
                ending = '\r\n' if line.endswith('\r\n') else '\n' if line.endswith('\n') else ''
                output.append(f"{indent}{key} = {fields[key]}{ending}")
        if output and not output[-1].endswith(('\n', '\r')):
            output[-1] += '\n'
        for key in new_fields:
            if key in fields and key not in emitted:
                output.append(f"{key} = {fields[key]}\n")
        return ''.join(output)

    def _serialize_blocks(self):
        block_data = {block.ext_name: block.get_data() for block in self.blocks}
        output = []
        emitted_groups = set()
        for section_name, section_text in self._source_sections:
            if not section_name:
                output.append(section_text)
                continue
            section_type, _ = self._section_type_and_fields(section_text)
            data = block_data.get(section_name)
            if data is None:
                continue
            fields = data.get(section_type)
            if fields is None:
                output.append(section_text)
                continue
            group = (section_name, section_type)
            baseline_fields = self._baseline_group_fields.get(section_name, {}).get(section_type, {})
            new_fields = (
                [key for key in fields if key not in baseline_fields]
                if group not in emitted_groups else []
            )
            removed_fields = set(baseline_fields) - set(fields)
            patched = self._patch_section(section_text, fields, new_fields, removed_fields)
            output.append(patched)
            emitted_groups.add(group)

        for block in self.blocks:
            if any(name == block.ext_name for name, _ in self._source_sections):
                continue
            if output and not output[-1].endswith(('\n', '\r')):
                output.append('\n')
            for type_name, fields in block_data[block.ext_name].items():
                output.append(f"[{block.ext_name}]\n")
                output.extend(f"{key} = {value}\n" for key, value in fields.items())
                output.append("\n")
        return ''.join(output).rstrip('\n')

    @staticmethod
    def _serialize_option_updates(text, updates):
        sections = AsteriskManager._split_sections(text)
        output = []
        seen = set()
        for section_name, section_text in sections:
            if not section_name or section_name not in updates:
                output.append(section_text)
                continue
            _, original_fields = AsteriskManager._section_type_and_fields(section_text)
            fields = dict(original_fields)
            for key, value in updates[section_name].items():
                if value:
                    fields[key] = value
                else:
                    fields.pop(key, None)
            new_fields = (
                [key for key in fields if key not in original_fields]
                if section_name not in seen else []
            )
            removed_fields = set(original_fields) - set(fields)
            output.append(
                AsteriskManager._patch_section(
                    section_text, fields, new_fields, removed_fields
                )
            )
            seen.add(section_name)

        for section_name, fields in updates.items():
            if section_name in seen:
                continue
            values = [(key, value) for key, value in fields.items() if value]
            if not values:
                continue
            if output and not output[-1].endswith(("\n", "\r")):
                output.append("\n")
            output.append(f"[{section_name}]\n")
            output.extend(f"{key} = {value}\n" for key, value in values)
        return "".join(output).rstrip("\n")

    def _duplicate_extension(self, source_block, new_name):
        names = {block.ext_name for block in self.blocks}
        if new_name in names:
            raise ValueError(f"An extension or PJSIP section named {new_name} already exists.")

        source_data = source_block.get_data()
        new_sections = {}
        section_names = {source_block.ext_name: new_name}
        linked_ids = set()

        endpoint = source_data.get("endpoint", {})
        for field in ("auth", "aors"):
            linked_ids.update(value.strip() for value in endpoint.get(field, "").split(",") if value.strip())

        for linked_id in linked_ids:
            linked_block = next((block for block in self.blocks if block.ext_name == linked_id), None)
            if linked_block is None:
                continue
            linked_data = linked_block.get_data()
            wanted_type = "auth" if "auth" in linked_data else "aor" if "aor" in linked_data else None
            if wanted_type is None or linked_id == source_block.ext_name:
                continue
            suffix = linked_id[len(source_block.ext_name):] if linked_id.startswith(source_block.ext_name) else ""
            cloned_id = new_name + suffix if suffix else f"{new_name}-{wanted_type}"
            if cloned_id in names or cloned_id in section_names.values():
                raise ValueError(f"The linked section {cloned_id} already exists.")
            section_names[linked_id] = cloned_id
            new_sections[cloned_id] = copy.deepcopy(linked_data)

        cloned_data = copy.deepcopy(source_data)
        for kind in ("auth", "aors"):
            values = [value.strip() for value in endpoint.get(kind, "").split(",") if value.strip()]
            mapped = [section_names.get(value, value) for value in values]
            if mapped and "endpoint" in cloned_data:
                cloned_data["endpoint"][kind] = ",".join(mapped)

        new_sections[new_name] = cloned_data

        for fields_by_type in new_sections.values():
            for type_name, fields in fields_by_type.items():
                for key, value in fields.items():
                    if key in ("auth", "aors") and type_name == "endpoint":
                        continue
                    if (
                        value == source_block.ext_name
                        and (
                            (type_name == "auth" and key == "username")
                            or (type_name == "endpoint" and key == "callerid")
                        )
                    ):
                        fields[key] = new_name

        for section_name, data in new_sections.items():
            self.blocks.append(ExtensionBlock(self.scrollable_frame, section_name, data, self))
        self.update_scroll_region()

    def _ensure_pjsip_active(self):
        if self._active_config_name != "pjsip.conf":
            self.config_name.set("pjsip.conf")
            self._switch_config()
        if "pjsip.conf" not in self.loaded_configs:
            messagebox.showwarning(
                "Configuration not loaded",
                "Load the configuration from the router before adding or editing extensions.",
                parent=self.root,
            )
            return False
        content = self._editor_content_for_active()
        self.config_contents["pjsip.conf"] = content
        self._parse_to_blocks(content)
        self.text_editor.delete(1.0, tk.END)
        self.text_editor.insert(tk.END, content)
        self._last_parsed_text = self.text_editor.get(1.0, tk.END)
        return True

    def _add_extension(self):
        if not self._ensure_pjsip_active():
            return
        ExtensionEditorDialog(self, None, {}, self._save_extension_dialog)

    def _selected_extension_name(self):
        selected = self.extension_tree.selection()
        return selected[0] if selected else ""

    def _edit_selected_extension(self):
        name = self._selected_extension_name()
        if not name or not self._ensure_pjsip_active():
            return
        data = self._current_pjsip_data()
        groups = data.get(name)
        if not groups or "endpoint" not in groups:
            messagebox.showerror("Extension not found", f"Endpoint [{name}] is no longer available.", parent=self.root)
            self._refresh_extension_list()
            return
        endpoint = groups["endpoint"]
        linked_auth = ExtensionEditorDialog._first_reference(endpoint.get("auth", ""))
        shared = [
            other_name
            for other_name, other_groups in data.items()
            if other_name != name
            and "endpoint" in other_groups
            and linked_auth
            in {
                part.strip()
                for part in other_groups["endpoint"].get("auth", "").split(",")
                if part.strip()
            }
        ]
        if shared and not messagebox.askyesno(
            "Shared authentication",
            f"Authentication [{linked_auth}] is shared with {', '.join(shared)}. "
            "Changes to its username or password will affect those extensions too. Continue?",
            parent=self.root,
        ):
            return
        linked_aor = ExtensionEditorDialog._first_reference(endpoint.get("aors", ""))
        shared_aors = [
            other_name
            for other_name, other_groups in data.items()
            if other_name != name
            and "endpoint" in other_groups
            and linked_aor
            in {
                part.strip()
                for part in other_groups["endpoint"].get("aors", "").split(",")
                if part.strip()
            }
        ]
        if shared_aors and not messagebox.askyesno(
            "Shared registration object",
            f"Address of record [{linked_aor}] is shared with {', '.join(shared_aors)}. "
            "Changes to its registration limit will affect those extensions too. Continue?",
            parent=self.root,
        ):
            return
        ExtensionEditorDialog(self, name, groups, self._save_extension_dialog)

    def _save_extension_dialog(self, old_name, values):
        if not self._ensure_pjsip_active():
            return False
        data = self._current_pjsip_data()
        name = values["extension"]
        adding = old_name is None
        if adding and (name in data or f"{name}-auth" in data):
            messagebox.showerror(
                "Duplicate extension",
                f"An extension or linked object named {name} already exists.",
                parent=self.root,
            )
            return False

        if not adding and name != old_name:
            if name in data or f"{name}-auth" in data:
                messagebox.showerror(
                    "Duplicate extension",
                    f"A PJSIP section named {name} already exists.",
                    parent=self.root,
                )
                return False
            source_block = next(
                (block for block in self.blocks if block.ext_name == old_name),
                None,
            )
            if source_block is None:
                messagebox.showerror("Extension not found", f"Endpoint [{old_name}] is unavailable.", parent=self.root)
                return False
            try:
                self._duplicate_extension(source_block, name)
            except ValueError as exc:
                messagebox.showerror("Cannot rename extension", str(exc), parent=self.root)
                return False
            data = self._current_pjsip_data()
            self._remove_endpoint_from_data(data, old_name)
            old_name = name

        if adding:
            auth_name = f"{name}-auth"
            aor_name = name
            if auth_name in data or aor_name in data:
                messagebox.showerror("Duplicate PJSIP section", "A linked auth or AOR section already exists.", parent=self.root)
                return False
            endpoint = {"type": "endpoint", "disallow": "all"}
            auth = {"type": "auth", "auth_type": "userpass"}
            aor = {"type": "aor"}
            data[name] = {"endpoint": endpoint}
            data[auth_name] = {"auth": auth}
            if aor_name == name:
                data[name]["aor"] = aor
            else:
                data[aor_name] = {"aor": aor}
            endpoint["auth"] = auth_name
            endpoint["aors"] = aor_name
        else:
            name = old_name
            groups = data[name]
            endpoint = groups.setdefault("endpoint", {"type": "endpoint"})
            auth_name = ExtensionEditorDialog._first_reference(endpoint.get("auth", ""))
            aor_name = ExtensionEditorDialog._first_reference(endpoint.get("aors", ""))
            if not auth_name:
                auth_name = f"{name}-auth"
                if auth_name in data and "auth" not in data[auth_name]:
                    messagebox.showerror("Invalid auth link", f"Section [{auth_name}] is not an auth object.", parent=self.root)
                    return False
                endpoint["auth"] = auth_name
            if not aor_name:
                aor_name = name
                endpoint["aors"] = aor_name
            auth = data.setdefault(auth_name, {}).setdefault(
                "auth", {"type": "auth", "auth_type": "userpass"}
            )
            aor_groups = data.setdefault(aor_name, {})
            aor = aor_groups.setdefault("aor", {"type": "aor"})

        endpoint["context"] = values["context"]
        for key in ("allow", "dtmf_mode", "transport", "direct_media", "media_encryption",
                    "callerid", "mailboxes", "call_group", "pickup_group"):
            value = values[key]
            if value:
                endpoint[key] = value
            elif key in endpoint:
                endpoint.pop(key)
        if values["nat"] == "NAT-friendly":
            endpoint.update(rtp_symmetric="yes", force_rport="yes", rewrite_contact="yes")
        elif values["nat"] == "Disabled":
            endpoint.update(rtp_symmetric="no", force_rport="no", rewrite_contact="no")

        auth["username"] = values["username"] or name
        if values["password"] and auth.get("auth_type", "userpass") != "userpass":
            messagebox.showerror(
                "Unsupported authentication change",
                "This authentication object is not userpass. Edit its credential in Advanced text.",
                parent=self.root,
            )
            return False
        if values["password"]:
            auth["password"] = values["password"]
        aor["max_contacts"] = values["max_contacts"]
        aor["remove_existing"] = values["remove_existing"]
        self._replace_blocks_with_data(data)
        if self.extension_tree.exists(name):
            self.extension_tree.selection_set(name)
            self.extension_tree.focus(name)
        self.status_bar_lbl.config(text="  Extension changes are in memory. Use Save & Reload to update the router.  ")
        return True

    @staticmethod
    def _remove_endpoint_from_data(data, name):
        groups = data.get(name, {})
        endpoint = groups.get("endpoint")
        if endpoint is None:
            return False
        links = {
            "auth": {
                part.strip() for part in endpoint.get("auth", "").split(",") if part.strip()
            },
            "aor": {
                part.strip() for part in endpoint.get("aors", "").split(",") if part.strip()
            },
        }
        groups.pop("endpoint", None)
        if not groups:
            data.pop(name, None)
        for object_type, refs in links.items():
            option = "auth" if object_type == "auth" else "aors"
            for linked_name in refs:
                used_elsewhere = any(
                    other_name != name
                    and "endpoint" in other_groups
                    and linked_name in {
                        part.strip()
                        for part in other_groups["endpoint"].get(option, "").split(",")
                        if part.strip()
                    }
                    for other_name, other_groups in data.items()
                )
                if used_elsewhere:
                    continue
                linked_groups = data.get(linked_name)
                if linked_groups:
                    linked_groups.pop(object_type, None)
                    if not linked_groups:
                        data.pop(linked_name, None)
        return True

    def _duplicate_selected_extension(self):
        name = self._selected_extension_name()
        if not name or not self._ensure_pjsip_active():
            return
        source = next((block for block in self.blocks if block.ext_name == name), None)
        if source is None:
            return
        endpoint = source.get_data().get("endpoint", {})
        data = self._current_pjsip_data()
        auth_names = [
            part.strip()
            for part in endpoint.get("auth", "").split(",")
            if part.strip()
        ]
        if any(
            data.get(auth_name, {}).get("auth", {}).get("auth_type", "userpass") != "userpass"
            for auth_name in auth_names
        ):
            messagebox.showwarning(
                "Advanced authentication",
                "This extension uses a non-userpass authentication method. Duplicate it in Advanced text.",
                parent=self.root,
            )
            return
        new_name = simpledialog.askstring(
            "Duplicate extension",
            f"New extension number/name (copy of {name}):",
            parent=self.root,
        )
        if not new_name:
            return
        new_name = new_name.strip()
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", new_name):
            messagebox.showerror("Invalid extension", "Use letters, numbers, dots, underscores, and hyphens.", parent=self.root)
            return
        password = simpledialog.askstring(
            "New SIP password",
            f"Set a new SIP password for extension {new_name}:",
            show="*",
            parent=self.root,
        )
        if password is None:
            return
        if not password or any(char in password for char in "\r\n"):
            messagebox.showerror("Invalid password", "Enter a non-empty password without line breaks.", parent=self.root)
            return
        try:
            self._duplicate_extension(source, new_name)
        except ValueError as exc:
            messagebox.showerror("Cannot duplicate", str(exc), parent=self.root)
            return
        data = self._current_pjsip_data()
        endpoint = data.get(new_name, {}).get("endpoint", {})
        auth_name = ExtensionEditorDialog._first_reference(endpoint.get("auth", ""))
        if auth_name and "auth" in data.get(auth_name, {}):
            data[auth_name]["auth"]["password"] = password
        self._replace_blocks_with_data(data)
        if self.extension_tree.exists(new_name):
            self.extension_tree.selection_set(new_name)
            self.extension_tree.focus(new_name)

    def _remove_selected_extension(self):
        name = self._selected_extension_name()
        if not name or not self._ensure_pjsip_active():
            return
        data = self._current_pjsip_data()
        groups = data.get(name, {})
        if "endpoint" not in groups:
            self._refresh_extension_list()
            return
        if not messagebox.askyesno(
            "Remove extension",
            f"Remove endpoint [{name}]? Linked auth/AOR objects used by other endpoints will be kept.",
            parent=self.root,
        ):
            return
        self._remove_endpoint_from_data(data, name)
        self._replace_blocks_with_data(data)
        self.status_bar_lbl.config(text="  Extension removed in memory. Use Save & Reload to update the router.  ")

    def _replace_blocks_with_data(self, data):
        for block in self.blocks:
            block.shadow.destroy()
        self.blocks = []
        for name, groups in data.items():
            if groups:
                self.blocks.append(ExtensionBlock(self.scrollable_frame, name, groups, self))
        self.update_scroll_region()
        self._sync_blocks_to_editor()

    def _sync_blocks_to_editor(self):
        content = self._serialize_blocks()
        self.text_editor.delete(1.0, tk.END)
        self.text_editor.insert(tk.END, content)
        self._last_parsed_text = self.text_editor.get(1.0, tk.END)
        self.config_contents["pjsip.conf"] = content
        self.loaded_configs.add("pjsip.conf")
        self._parse_to_blocks(content)
        self._refresh_extension_list()

    def _get_ssh_client(self, hostname, username, password):
        return OpenSSHTransport(hostname, username, password)

    def _set_status(self, msg, color):
        self.status.config(text=f"● {msg}", fg=color)

    def _load_file(self):
        if self.operation_in_progress:
            return
        self.operation_in_progress = True
        connection = (self.ip.get().strip(), self.user.get().strip(), self.password.get())
        self._set_configuration_editing_enabled(False)
        self._set_status("Loading...", CURRENT_THEME['warning'])
        self.load_btn.config(state=tk.DISABLED)
        self.discard_btn.config(state=tk.DISABLED)
        self.check_btn.config(state=tk.DISABLED)
        self.save_btn.config(state=tk.DISABLED)

        def task():
            contents = {}
            errors = {}
            try:
                client = self._get_ssh_client(*connection)
                for config_name, config_path in CONFIG_PATHS.items():
                    try:
                        contents[config_name] = client.read_file(config_path)
                    except Exception as exc:
                        errors[config_name] = str(exc)
                        if config_name == "pjsip.conf":
                            break
            except Exception as exc:
                errors["connection"] = str(exc)
            self._ui_queue.put(
                lambda contents=contents, errors=errors: self._finish_load(contents, errors)
            )

        threading.Thread(target=task, daemon=True).start()

    def _discard_and_reload(self):
        if self.operation_in_progress:
            return
        if not self.loaded_configs:
            self._load_file()
            return
        if not messagebox.askyesno(
            "Discard local edits?",
            "Discard all unsaved changes and reload the configuration files from the router?",
            parent=self.root,
        ):
            return
        self._load_file()

    def _finish_load(self, contents, errors):
        self.operation_in_progress = False
        self.load_btn.config(state=tk.NORMAL)
        if "pjsip.conf" not in contents:
            self._set_configuration_editing_enabled(True)
            self.save_btn.config(state=tk.NORMAL if self.loaded_configs else tk.DISABLED)
            self.discard_btn.config(state=tk.NORMAL if self.loaded_configs else tk.DISABLED)
            self.check_btn.config(state=tk.NORMAL if self.loaded_configs else tk.DISABLED)
            self._set_status("Load failed", CURRENT_THEME['error'])
            detail = errors.get("pjsip.conf", errors.get("connection", "pjsip.conf was not loaded."))
            messagebox.showerror("Configuration load failed", detail, parent=self.root)
            return

        self.config_contents = dict(contents)
        self.original_configs = dict(contents)
        self.loaded_configs = set(contents)
        self.config_load_errors = dict(errors)
        self.feature_form_baseline = {}
        self.parking_form_baseline = {}
        self._set_configuration_editing_enabled(True)
        self.config_name.set("pjsip.conf")
        self._active_config_name = "pjsip.conf"
        self.subtitle_lbl.config(text="Router  •  pjsip.conf")
        self.notebook.select(self.extension_tab)
        self.text_editor.delete(1.0, tk.END)
        self.text_editor.insert(tk.END, contents["pjsip.conf"])
        self._last_parsed_text = contents["pjsip.conf"]
        self._parse_to_blocks(contents["pjsip.conf"])
        self._refresh_extension_list()
        self._refresh_feature_form(refresh_values=True)
        self.load_btn.config(state=tk.DISABLED)
        self.save_btn.config(state=tk.NORMAL)
        self.discard_btn.config(state=tk.NORMAL)
        self.check_btn.config(state=tk.NORMAL)
        self._refresh_advanced_file_buttons()
        self._set_status("Configuration loaded", CURRENT_THEME['success'])
        if errors:
            detail = "\n".join(f"{name}: {error}" for name, error in errors.items())
            messagebox.showwarning(
                "Some optional files could not be loaded",
                "PJSIP was loaded, but some related files are unavailable. "
                "Those settings cannot be edited or cross-checked in this session:\n\n" + detail,
                parent=self.root,
            )

    @staticmethod
    def _config_text_is_same(left, right):
        return left.rstrip("\n") == right.rstrip("\n")

    def _collect_pending_config_edits(self):
        if "pjsip.conf" not in self.loaded_configs:
            raise ValueError("Load the configuration from the router before saving.")
        if self._active_config_name in self.loaded_configs:
            self.config_contents[self._active_config_name] = (
                self._editor_content_for_active().rstrip("\n")
            )
        self._stage_feature_forms()
        return {
            config_name: self.config_contents[config_name].rstrip("\n")
            for config_name in self.loaded_configs
        }

    def _save_file(self):
        if self.operation_in_progress:
            return
        try:
            contents = self._collect_pending_config_edits()
        except ValueError as exc:
            messagebox.showerror("Cannot save configuration", str(exc), parent=self.root)
            return
        changed = [
            config_name
            for config_name, content in contents.items()
            if not self._config_text_is_same(
                content, self.original_configs.get(config_name, content)
            )
        ]
        if not changed:
            self._set_status("No unsaved changes", CURRENT_THEME["text_dim"])
            return

        warnings = self._current_configuration_warnings(contents)
        if warnings and not messagebox.askyesno(
            "Review configuration warnings",
            "Potential issues were found:\n\n"
            + "\n".join(f"• {warning}" for warning in warnings)
            + "\n\nSave and reload anyway?",
            parent=self.root,
        ):
            return

        save_order = (
            "extensions.conf",
            "features.conf",
            "res_parking.conf",
            "voicemail.conf",
            "pjsip.conf",
            "asterisk.conf",
        )
        changed.sort(key=save_order.index)
        connection = (self.ip.get().strip(), self.user.get().strip(), self.password.get())
        self.operation_in_progress = True
        self._set_status(f"Saving {len(changed)} changed file(s)...", CURRENT_THEME["warning"])
        self._set_configuration_editing_enabled(False)
        self.save_btn.config(state=tk.DISABLED)
        self.load_btn.config(state=tk.DISABLED)
        self.discard_btn.config(state=tk.DISABLED)
        self.check_btn.config(state=tk.DISABLED)

        def task():
            successful = []
            failure_name = ""
            error = ""
            try:
                client = self._get_ssh_client(*connection)
                if "pjsip.conf" in changed:
                    failure_name = "PJSIP codec validation"
                    codec_output = client.run(
                        "asterisk -rx 'core show codecs audio'"
                    ).decode("utf-8", errors="replace")
                    supported_codecs = self._supported_codec_names(codec_output)
                    self._validate_codecs(contents["pjsip.conf"], supported_codecs)
                for config_name in changed:
                    failure_name = config_name
                    reload_command = RELOAD_COMMANDS.get(config_name)
                    output = client.replace_file(
                        CONFIG_PATHS[config_name],
                        contents[config_name],
                        reload_command,
                    )
                    successful.append(
                        (config_name, output.decode("utf-8", errors="replace").strip())
                    )
            except Exception as exc:
                error = str(exc)
            self._ui_queue.put(
                lambda successful=successful, failure_name=failure_name, error=error:
                    self._finish_save(successful, contents, failure_name, error)
            )

        threading.Thread(target=task, daemon=True).start()

    def _finish_save(self, successful, contents, failure_name="", error=""):
        self.operation_in_progress = False
        self._set_configuration_editing_enabled(True)
        self.save_btn.config(state=tk.NORMAL)
        self.load_btn.config(state=tk.DISABLED if self.loaded_configs else tk.NORMAL)
        self.discard_btn.config(state=tk.NORMAL if self.loaded_configs else tk.DISABLED)
        self.check_btn.config(state=tk.NORMAL if self.loaded_configs else tk.DISABLED)
        for config_name, _output in successful:
            self.config_contents[config_name] = contents[config_name]
            self.original_configs[config_name] = contents[config_name]
        self._update_form_baselines_from_configs(
            {config_name for config_name, _output in successful}
        )
        self._refresh_extension_list()
        self._refresh_feature_form(refresh_values=False)
        self._refresh_voicemail_list()
        self._refresh_advanced_file_buttons()

        reload_results = []
        manual_actions = []
        for config_name, output in successful:
            reload_command = RELOAD_COMMANDS.get(config_name)
            if reload_command:
                detail = f"{config_name}: {reload_command} succeeded"
                if output:
                    detail += f" — {output}"
                reload_results.append(detail)
            elif config_name == "asterisk.conf":
                manual_actions.append("asterisk.conf requires an Asterisk restart.")
            else:
                manual_actions.append(
                    f"{config_name} was saved; reload it manually or restart Asterisk."
                )

        if error:
            applied = (
                "Successfully applied before the failure: "
                + ", ".join(name for name, _ in successful)
                + ". "
                if successful else ""
            )
            self._set_status(
                "Save failed" if not successful else "Partially saved",
                CURRENT_THEME["error"],
            )
            messagebox.showerror(
                "Save or reload failed",
                f"{applied}Failure at {failure_name}:\n{error}",
                parent=self.root,
            )
            return

        if manual_actions:
            reload_results.extend(manual_actions)
            self._set_status("Saved; some changes need manual action", CURRENT_THEME["warning"])
        else:
            self._set_status("Saved and reloaded successfully", CURRENT_THEME["success"])
        messagebox.showinfo(
            "Save complete",
            "\n".join(reload_results) or "Configuration files saved.",
            parent=self.root,
        )


if __name__ == "__main__":
    root = tk.Tk()
    app = AsteriskManager(root)
    root.mainloop()