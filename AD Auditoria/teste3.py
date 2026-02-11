import customtkinter as ctk
from tkinter import ttk
import threading
import wmi
import pythoncom
from ldap3 import Server, Connection, ALL, SIMPLE
from datetime import datetime
import json
import os

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("dark-blue")

CONFIG_FILE = "hagana_config.json"

class HaganaApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Hagana - Asset Manager")
        self.geometry("1400x900")
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.assets_data = {}
        self.online_hosts = 0
        self.profiles = self.load_config()
        self.current_profile = "Padrão"

        self.setup_sidebar()
        self.setup_main_area()
        self.update_inputs_from_profile("Padrão")

    def load_config(self):
        default = {"Padrão": {"server": "", "user": "", "base_dn": ""}}
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except: return default
        return default

    def save_config(self):
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(self.profiles, f, indent=4)
        self.log("Configurações salvas com sucesso.")

    def setup_sidebar(self):
        self.sidebar_frame = ctk.CTkFrame(self, width=200, corner_radius=0)
        self.sidebar_frame.grid(row=0, column=0, sticky="nsew")
        
        ctk.CTkLabel(self.sidebar_frame, text="Hagana Admin", font=("Arial", 20, "bold")).grid(row=0, padx=20, pady=20)
        
        self.option_profile = ctk.CTkOptionMenu(self.sidebar_frame, values=list(self.profiles.keys()), command=self.change_profile)
        self.option_profile.grid(row=1, padx=20, pady=10)
        
        self.entry_server = ctk.CTkEntry(self.sidebar_frame, placeholder_text="Servidor IP/DNS")
        self.entry_server.grid(row=2, padx=20, pady=5)
        
        self.entry_user = ctk.CTkEntry(self.sidebar_frame, placeholder_text="User (DOM\\adm)")
        self.entry_user.grid(row=3, padx=20, pady=5)
        
        self.entry_pass = ctk.CTkEntry(self.sidebar_frame, placeholder_text="Password", show="*")
        self.entry_pass.grid(row=4, padx=20, pady=5)
        
        self.entry_dn = ctk.CTkEntry(self.sidebar_frame, placeholder_text="Base DN (DC=x,DC=y)")
        self.entry_dn.grid(row=5, padx=20, pady=5)

        ctk.CTkButton(self.sidebar_frame, text="⚡ Sincronizar AD", command=self.start_sync, fg_color="#0066cc").grid(row=6, padx=20, pady=20)

    def setup_main_area(self):
        self.main_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.main_frame.grid(row=0, column=1, sticky="nsew", padx=20, pady=20)
        
        # Cards de Status
        self.cards_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.cards_frame.pack(fill="x", pady=10)
        
        self.card_total = self.create_card("Total Assets", "0", "#2d2d2d")
        self.card_online = self.create_card("Online (WMI)", "0", "#1e4d2b")
        
        # Tabela de Inventário
        self.tree = ttk.Treeview(self.main_frame, columns=("status", "host", "ip"), show="headings")
        self.tree.heading("status", text="STS"); self.tree.heading("host", text="Host"); self.tree.heading("ip", text="IP")
        self.tree.pack(fill="both", expand=True, pady=10)
        
        ctk.CTkButton(self.main_frame, text="Executar Auditoria Profunda", command=self.audit_selected, fg_color="#d32f2f").pack(pady=5)
        
        self.console_log = ctk.CTkTextbox(self.main_frame, height=250, font=("Consolas", 11))
        self.console_log.pack(fill="x")

    def create_card(self, title, val, color):
        f = ctk.CTkFrame(self.cards_frame, fg_color=color, corner_radius=10)
        f.pack(side="left", expand=True, fill="both", padx=5)
        ctk.CTkLabel(f, text=title).pack(pady=5)
        l = ctk.CTkLabel(f, text=val, font=("Arial", 30, "bold"))
        l.pack(pady=10)
        return l

    def log(self, msg):
        self.console_log.insert("0.0", f"[{datetime.now().strftime('%H:%M:%S')}] {msg}\n")

    def change_profile(self, p):
        self.update_inputs_from_profile(p)

    def update_inputs_from_profile(self, p):
        d = self.profiles.get(p, {})
        self.entry_server.delete(0, 'end'); self.entry_server.insert(0, d.get("server", ""))
        self.entry_user.delete(0, 'end'); self.entry_user.insert(0, d.get("user", ""))
        self.entry_dn.delete(0, 'end'); self.entry_dn.insert(0, d.get("base_dn", ""))

    def start_sync(self):
        self.log(f"A iniciar sincronização com {self.entry_server.get()}...")
        threading.Thread(target=self.sync_ad_data, daemon=True).start()

    def sync_ad_data(self):
        try:
            s = Server(self.entry_server.get(), get_info=ALL)
            c = Connection(s, user=self.entry_user.get(), password=self.entry_pass.get(), authentication=SIMPLE, auto_bind=True)
            c.search(self.entry_dn.get(), '(objectClass=computer)', attributes=['cn', 'dNSHostName'])
            
            self.after(0, lambda: [self.tree.delete(i) for i in self.tree.get_children()])
            self.assets_data = {}
            for ent in c.entries:
                dns = str(ent.dNSHostName) if ent.dNSHostName else str(ent.cn)
                iid = self.tree.insert("", "end", values=("⚪", str(ent.cn), "..."))
                self.assets_data[iid] = {"dns": dns, "user": self.entry_user.get(), "pwd": self.entry_pass.get(), "hn": str(ent.cn)}
            
            self.after(0, lambda: self.card_total.configure(text=str(len(c.entries))))
            self.log("Sincronização LDAP concluída.")
            c.unbind()
        except Exception as e: 
            self.after(0, lambda: self.log(f"Erro AD: {e}"))

    def audit_selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("Aviso", "Selecione uma máquina na lista.")
            return
        for iid in sel:
            threading.Thread(target=self.run_wmi_audit, args=(iid,), daemon=True).start()

    def run_wmi_audit(self, iid):
        pythoncom.CoInitialize()
        data = self.assets_data[iid]
        self.tree.set(iid, "status", "⏳")
        
        try:
            # Conexão WMI com as credenciais fornecidas
            w = wmi.WMI(computer=data['dns'], user=data['user'], password=data['pwd'])
            
            # Coleta de IP (teste de conectividade real)
            ip = "N/A"
            for nic in w.Win32_NetworkAdapterConfiguration(IPEnabled=True):
                ip = nic.IPAddress[0]
                break
            
            self.after(0, lambda: self.update_success(iid, ip, data['hn']))
            
        except pythoncom.com_error as ce:
            # Captura o erro "Acesso Negado" ou "RPC Indisponível" visto nas imagens
            err_msg = str(ce)
            self.after(0, lambda: self.tree.set(iid, "status", "🔴"))
            
            if "-2147024891" in err_msg:
                self.after(0, lambda: self.log(f"Falha em {data['hn']}: ACESSO NEGADO. Verifique se o utilizador é Admin Local."))
            elif "-2147023174" in err_msg:
                self.after(0, lambda: self.log(f"Falha em {data['hn']}: RPC INDISPONÍVEL. Máquina offline ou Firewall a bloquear."))
            else:
                self.after(0, lambda: self.log(f"Erro WMI em {data['hn']}: {ce}"))
                
        except Exception as e:
            self.after(0, lambda: self.tree.set(iid, "status", "🔴"))
            self.after(0, lambda: self.log(f"Erro inesperado em {data['hn']}: {e}"))
            
        finally: 
            pythoncom.CoUninitialize()

    def update_success(self, iid, ip, hn):
        self.tree.set(iid, "status", "🟢")
        self.tree.set(iid, "ip", ip)
        self.online_hosts += 1
        self.card_online.configure(text=str(self.online_hosts))
        self.log(f"Auditoria concluída com sucesso: {hn}")

if __name__ == "__main__":
    app = HaganaApp()
    app.mainloop()
