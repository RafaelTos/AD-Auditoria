import customtkinter as ctk
from tkinter import ttk, messagebox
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
        self.total_hosts = 0
        self.online_hosts = 0

        self.profiles = self.load_config()
        self.current_profile = "Padrão"

        self.setup_sidebar()
        self.setup_main_area()
        self.update_inputs_from_profile("Padrão")

    def load_config(self):
        default_config = {
            "Padrão": {"server": "", "user": "", "base_dn": ""},
            "Lab Casa": {"server": "192.168.10.10", "user": "corp\\admin", "base_dn": "DC=corp,DC=lab"},
            "Produção": {"server": "10.0.0.1", "user": "domain\\admin", "base_dn": "DC=empresa,DC=local"}
        }
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                return default_config
        return default_config

    def save_config(self):
        try:
            with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.profiles, f, indent=4)
            self.log("Configurações salvas com sucesso.")
        except Exception as e:
            self.log(f"Erro ao salvar config: {e}")

    def setup_sidebar(self):
        self.sidebar_frame = ctk.CTkFrame(self, width=200, corner_radius=0)
        self.sidebar_frame.grid(row=0, column=0, sticky="nsew")
        self.sidebar_frame.grid_rowconfigure(4, weight=1)

        self.logo_label = ctk.CTkLabel(self.sidebar_frame, text="Hagana Admin", font=ctk.CTkFont(size=20, weight="bold"))
        self.logo_label.grid(row=0, column=0, padx=20, pady=(20, 10))

        self.btn_dashboard = ctk.CTkButton(self.sidebar_frame, text=" Dashboard", command=self.show_dashboard_view, height=40, anchor="w", fg_color="transparent")
        self.btn_dashboard.grid(row=1, column=0, padx=20, pady=10, sticky="ew")

        self.btn_inventory = ctk.CTkButton(self.sidebar_frame, text=" Inventário & Audit", command=self.show_inventory_view, height=40, anchor="w", fg_color="transparent")
        self.btn_inventory.grid(row=2, column=0, padx=20, pady=10, sticky="ew")

        self.lbl_conn = ctk.CTkLabel(self.sidebar_frame, text="PERFIL DE CONEXÃO:", anchor="w", font=ctk.CTkFont(size=12, weight="bold"))
        self.lbl_conn.grid(row=5, column=0, padx=20, pady=(10,0), sticky="w")

        self.option_profile = ctk.CTkOptionMenu(self.sidebar_frame, values=list(self.profiles.keys()), command=self.change_profile)
        self.option_profile.grid(row=6, column=0, padx=20, pady=5)
        self.option_profile.set("Padrão")

        self.entry_server = ctk.CTkEntry(self.sidebar_frame, placeholder_text="Servidor IP/DNS")
        self.entry_server.grid(row=7, column=0, padx=20, pady=5)

        self.entry_user = ctk.CTkEntry(self.sidebar_frame, placeholder_text="User (DOM\\adm)")
        self.entry_user.grid(row=8, column=0, padx=20, pady=5)

        self.entry_pass = ctk.CTkEntry(self.sidebar_frame, placeholder_text="Password", show="*")
        self.entry_pass.grid(row=9, column=0, padx=20, pady=5)

        self.entry_dn = ctk.CTkEntry(self.sidebar_frame, placeholder_text="Base DN (DC=x,DC=y)")
        self.entry_dn.grid(row=10, column=0, padx=20, pady=5)

        self.btn_save = ctk.CTkButton(self.sidebar_frame, text="💾 Salvar Perfil", command=self.update_current_profile_data, fg_color="#444", height=25)
        self.btn_save.grid(row=11, column=0, padx=20, pady=(10, 5))

        self.btn_connect = ctk.CTkButton(self.sidebar_frame, text="⚡ AD Hagana", command=self.start_sync, fg_color="#0066cc")
        self.btn_connect.grid(row=12, column=0, padx=20, pady=(5, 20))

    def change_profile(self, new_profile):
        self.current_profile = new_profile
        self.update_inputs_from_profile(new_profile)
        self.log(f"Perfil alterado para: {new_profile}")

    def update_inputs_from_profile(self, profile_name):
        data = self.profiles.get(profile_name, {})
        for entry, key in [(self.entry_server, "server"), (self.entry_user, "user"), (self.entry_dn, "base_dn")]:
            entry.delete(0, "end")
            entry.insert(0, data.get(key, ""))

    def update_current_profile_data(self):
        self.profiles[self.current_profile] = {
            "server": self.entry_server.get(),
            "user": self.entry_user.get(),
            "base_dn": self.entry_dn.get()
        }
        self.save_config()

    def setup_main_area(self):
        self.main_frame = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        self.main_frame.grid(row=0, column=1, sticky="nsew", padx=20, pady=20)
        self.view_dashboard = self.create_dashboard_view()
        self.view_inventory = self.create_inventory_view()
        self.show_dashboard_view()

    def create_dashboard_view(self):
        frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        ctk.CTkLabel(frame, text="Visão Geral da Infraestrutura", font=ctk.CTkFont(size=24, weight="bold")).pack(anchor="w", pady=(0, 20))
        cards_frame = ctk.CTkFrame(frame, fg_color="transparent")
        cards_frame.pack(fill="x", pady=10)
        self.card_total = self.create_kpi_card(cards_frame, "Total Assets", "0", "#2d2d2d")
        self.card_online = self.create_kpi_card(cards_frame, "Online (WMI)", "0", "#1e4d2b")
        self.card_offline = self.create_kpi_card(cards_frame, "Falha / Erro", "0", "#4d1e1e")
        for card in [self.card_total, self.card_online, self.card_offline]: card.pack(side="left", expand=True, fill="both", padx=5)
        
        ctk.CTkLabel(frame, text="Log de Atividades", font=ctk.CTkFont(size=14)).pack(anchor="w", pady=(20, 5))
        self.console_log = ctk.CTkTextbox(frame, height=400, font=("Consolas", 12))
        self.console_log.pack(fill="both", expand=True)
        return frame

    def create_kpi_card(self, parent, title, value, color):
        card = ctk.CTkFrame(parent, fg_color=color, corner_radius=10)
        ctk.CTkLabel(card, text=title).pack(pady=(15, 0))
        lbl_v = ctk.CTkLabel(card, text=value, font=ctk.CTkFont(size=40, weight="bold"))
        lbl_v.pack(pady=(0, 15))
        card.value_label = lbl_v
        return card

    def create_inventory_view(self):
        frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        controls = ctk.CTkFrame(frame, height=50, fg_color="transparent")
        controls.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(controls, text="Inventário", font=ctk.CTkFont(size=24, weight="bold")).pack(side="left")
        ctk.CTkButton(controls, text="Auditoria Profunda", command=self.audit_selected, fg_color="#d32f2f").pack(side="right", padx=5)

        self.tree = ttk.Treeview(frame, columns=("status", "host", "ip", "os"), show="headings")
        for col, text in [("status", "STS"), ("host", "Host"), ("ip", "IP"), ("os", "OS")]:
            self.tree.heading(col, text=text)
            self.tree.column(col, width=100 if col != "os" else 300)
        self.tree.pack(fill="both", expand=True)

        self.details_panel = ctk.CTkTabview(frame, height=250)
        self.details_panel.pack(fill="x", pady=(10, 0))
        self.txt_hw = ctk.CTkTextbox(self.details_panel.add("Hardware"))
        self.txt_sw = ctk.CTkTextbox(self.details_panel.add("Software"))
        self.txt_hw.pack(fill="both", expand=True); self.txt_sw.pack(fill="both", expand=True)
        return frame

    def show_dashboard_view(self):
        self.view_inventory.pack_forget(); self.view_dashboard.pack(fill="both", expand=True)

    def show_inventory_view(self):
        self.view_dashboard.pack_forget(); self.view_inventory.pack(fill="both", expand=True)

    def log(self, msg):
        self.console_log.insert("0.0", f"[{datetime.now().strftime('%H:%M:%S')}] {msg}\n")

    def start_sync(self):
        self.update_current_profile_data()
        threading.Thread(target=self.sync_ad_data, daemon=True).start()

    def sync_ad_data(self):
        try:
            s = Server(self.entry_server.get(), get_info=ALL)
            c = Connection(s, user=self.entry_user.get(), password=self.entry_pass.get(), authentication=SIMPLE, auto_bind=True)
            c.search(self.entry_dn.get(), '(objectClass=computer)', attributes=['cn', 'dNSHostName', 'operatingSystem'])
            
            self.after(0, lambda: [self.tree.delete(i) for i in self.tree.get_children()])
            self.assets_data = {}
            
            for ent in c.entries:
                hn, dns = str(ent.cn), (str(ent.dNSHostName) if ent.dNSHostName else str(ent.cn))
                iid = self.tree.insert("", "end", values=("⚪", hn, "...", str(ent.operatingSystem) or "Unknown"))
                self.assets_data[iid] = {"hostname": hn, "dns": dns, "user": self.entry_user.get(), "pwd": self.entry_pass.get()}

            self.after(0, lambda: self.card_total.value_label.configure(text=str(len(c.entries))))
            self.log("Sincronização AD concluída.")
            c.unbind()
        except Exception as e:
            self.log(f"Erro AD: {e}")

    def audit_selected(self):
        sel = self.tree.selection()
        if sel: threading.Thread(target=self.run_wmi_audit, args=(sel[0], self.assets_data[sel[0]]), daemon=True).start()

    def run_wmi_audit(self, iid, data):
        pythoncom.CoInitialize()
        self.tree.set(iid, "status", "⏳")
        try:
            # Conexão WMI Otimizada
            w = wmi.WMI(computer=data['dns'], user=data['user'], password=data['pwd'])
            
            # Hardware
            cs = w.Win32_ComputerSystem()[0]
            cpu = w.Win32_Processor()[0].Name
            ip = next((nic.IPAddress[0] for nic in w.Win32_NetworkAdapterConfiguration(IPEnabled=True)), "N/A")

            # Software via Registro (MUITO mais rápido que Win32_Product)
            soft_list = []
            reg = w.StdRegProv
            hklm = 0x80000002
            paths = ["SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall", 
                     "SOFTWARE\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall"]
            
            for p in paths:
                _, keys = reg.EnumKey(hDefKey=hklm, sSubKeyName=p)
                if keys:
                    for k in keys:
                        _, name = reg.GetStringValue(hDefKey=hklm, sSubKeyName=f"{p}\\{k}", sValueName="DisplayName")
                        if name: soft_list.append(name)

            self.after(0, lambda: self.update_ui_success(iid, ip, cpu, cs.TotalPhysicalMemory, soft_list))
        except Exception as e:
            self.after(0, lambda: self.log(f"Falha WMI em {data['hostname']}: {e}"))
            self.tree.set(iid, "status", "🔴")
        finally:
            pythoncom.CoUninitialize()

    def update_ui_success(self, iid, ip, cpu, ram, softs):
        self.tree.set(iid, "status", "🟢")
        self.tree.set(iid, "ip", ip)
        hw_text = f"CPU: {cpu}\nRAM: {int(ram)/1073741824:.1f} GB"
        self.update_details(hw_text, "\n".join(sorted(set(softs))))
        self.online_hosts += 1
        self.card_online.value_label.configure(text=str(self.online_hosts))

    def update_details(self, hw, sw):
        self.txt_hw.delete("0.0", "end"); self.txt_hw.insert("0.0", hw)
        self.txt_sw.delete("0.0", "end"); self.txt_sw.insert("0.0", sw)

if __name__ == "__main__":
    HaganaApp().mainloop()
