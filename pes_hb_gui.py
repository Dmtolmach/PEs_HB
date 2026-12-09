#!/usr/bin/env python3
"""
PEs-HB launcher — GUI to build fort.8 and run the Fortran LLPS solver.

Requires: pip install customtkinter
"""
import json
import os
import queue
import signal
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk

ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")

# ----------------------------------------------------------------------
# Defaults
# ----------------------------------------------------------------------
EJECUTABLE_DEFECTO = os.path.expanduser("~/Desktop/proyects/PEs_HB/poltot_fijo/PEs-HB")
CONFIG_PATH = os.path.expanduser("~/.pes_hb_gui.json")
NOMBRE_INPUT = "fort.8"

LINEA_FINAL_REFERENCIA = (
    "   3.3728730865886852E-008   5.6768139328561766E-005   "
    "5.6800033687223379E-005   1.0009398331595342E-003   "
    "9.9935507435880248E-004   4.6758492478868411E-005   "
    "4.6799351699976295E-005   3.3728730865886852E-008  "
    "-1.3700000000000001        1.0000000000000000              "
    "500         500   10.4810162582306354295269557042047381         "
    "10.4810162582306354295269557042047381         "
    "14.112257468225932        6.0200000000000002E-003"
)

VALORES_DEFECTO = {
    "ma": "500  50 1", "mb": "500 50 1", "vp": "0.085", "rsal": "0.25",
    "ratio": "0. -1 1 #1 40", "xma": "-11 -2 8000", "pk0": "-1.35 -1.6 1",
    "pkaA": "4.3", "pkAB": "11", "pka_aio": "-0.8 -1.2 1",
    "pka_bio1": "-0.8 -1.2 1", "pka_bio2": "2 -2. 1", "p6": "7",
    "chi": "0.1075", "juiston": "0",
}

# (section title, [(number, label, key, hint), ...])
SECCIONES = [
    ("Chain length & potentials", [
        ("1", "Ma  (min max npasos)", "ma", "Length of polymer A"),
        ("2", "Mb  (min max npasos)", "mb", "Length of polymer B"),
        ("3", "Vp  (vpol)", "vp", "Segment volume"),
        ("4", "Vs  (rsal)", "rsal", "Salt ion radius"),
    ]),
    ("Sweeps", [
        ("5", "log10(ratio) min max npasos", "ratio", "Text after # is a comment"),
        ("6", "log10(xma) min max npasos", "xma", "Concentration sweep"),
    ]),
    ("Acidity constants (pKa)", [
        ("7", "pk0", "pk0", ""),
        ("8", "pkaA", "pkaA", ""),
        ("9", "pKAB", "pkAB", ""),
        ("10", "pkA_Aio", "pka_aio", ""),
        ("11", "pkA_Bio (first)", "pka_bio1", ""),
        ("12", "pkA_Bio (second)", "pka_bio2", ""),
    ]),
    ("Other parameters", [
        ("13", "p6", "p6", ""),
        ("14", "chi", "chi", "Flory–Huggins χ"),
        ("15", "juiston0", "juiston", ""),
    ]),
]
ORDEN_CLAVES = [c for _, campos in SECCIONES for (_, _, c, _) in campos]

# Expected number of values per line (used for warnings only)
N_ESPERADO = {
    "ma": 3, "mb": 3, "vp": 1, "rsal": 1, "ratio": 3, "xma": 3, "pk0": 3,
    "pkaA": 1, "pkAB": 1, "pka_aio": 3, "pka_bio1": 3, "pka_bio2": 3,
    "p6": 1, "chi": 1, "juiston": 1, "linea_final": 16,
}

# Comment lines exactly as the Fortran code expects them
PLANTILLA_FORT8 = """# Ma#
{ma}
#0  Mb #
{mb}
#vpol
{vp}
#rsal
{rsal}
# log10(ratio) min max npasos 3
{ratio}
#log10(xma) min max npasos
{xma}
#pk0#
{pk0}
#pkaA
{pkaA}
#pKAB
{pkAB}
#pkA_Aio
{pka_aio}
#pkA_Bio
{pka_bio1}
#pkA_Bio
{pka_bio2}
#p6
{p6}
#chi#
{chi}
#juiston0#
{juiston}
#xmAinitalpha(basura) xmNainitalpha(basura)  xmBinitalpha xmClinitalph xmAinitbeta xmNainitbeta  xmBinitbeta xmClinitbeta#
{linea_final}
"""

COLOR_ACENTO = "#1f77b4"
COLOR_ACENTO_HOVER = "#125585"
COLOR_PELIGRO = "#d32f2f"
COLOR_PELIGRO_HOVER = "#9a0007"
COLOR_ERROR_BORDE = "#e53935"


# ----------------------------------------------------------------------
# Pure helpers (no GUI) — easy to test
# ----------------------------------------------------------------------
def tokens(valor):
    """Numeric tokens of a line, ignoring an inline '#' comment."""
    return valor.split("#", 1)[0].split()


def es_numero(t):
    try:
        float(t.replace("D", "E").replace("d", "e"))
        return True
    except ValueError:
        return False


def validar(datos):
    """Return (errors, warnings): lists of (key, message)."""
    errores, avisos = [], []
    for clave, valor in datos.items():
        toks = tokens(valor)
        malos = [t for t in toks if not es_numero(t)]
        if not toks:
            errores.append((clave, "empty"))
        elif malos:
            errores.append((clave, f"not a number: {' '.join(malos)}"))
        elif clave in N_ESPERADO and len(toks) != N_ESPERADO[clave]:
            avisos.append((clave, f"{len(toks)} values, expected {N_ESPERADO[clave]}"))
    return errores, avisos


def generar_fort8(datos):
    return PLANTILLA_FORT8.format(**datos)


def leer_fort8(texto):
    """Parse a fort.8: the non-comment lines, in order, map onto the 16 fields."""
    lineas = [l.rstrip("\n") for l in texto.splitlines()]
    valores = [l for l in lineas if l.strip() and not l.lstrip().startswith("#")]
    claves = ORDEN_CLAVES + ["linea_final"]
    if len(valores) < len(claves):
        raise ValueError(f"found {len(valores)} data lines, expected {len(claves)}")
    return {c: v.strip() if c != "linea_final" else v for c, v in zip(claves, valores)}


# ----------------------------------------------------------------------
# GUI
# ----------------------------------------------------------------------
class AplicacionFortran(ctk.CTk):

    def __init__(self):
        super().__init__()
        self.title("PEs-HB launcher")
        self.geometry("1040x820")
        self.minsize(900, 640)

        self.proceso = None
        self.abortado = False
        self.t_inicio = None
        self.entradas = {}
        self.cola = queue.Queue()

        cfg = self._cargar_config()
        self.var_exe = tk.StringVar(value=cfg.get("ejecutable", EJECUTABLE_DEFECTO))
        self.var_dir = tk.StringVar(value=cfg.get("directorio", ""))
        self.var_dir_exe = tk.BooleanVar(value=cfg.get("usar_dir_exe", True))

        self._construir_interfaz()
        if cfg.get("parametros"):
            self._aplicar_valores(cfg["parametros"])
        self._actualizar_dir_estado()

        self.protocol("WM_DELETE_WINDOW", self._al_cerrar)
        self.after(100, self._vaciar_cola)
        self.log("Ready.")

    # ---------------- layout ----------------
    def _construir_interfaz(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self._crear_cabecera()
        self._crear_rutas()
        self._crear_cuerpo()
        self._crear_consola()

    def _boton_sec(self, padre, texto, cmd, ancho=100):
        return ctk.CTkButton(
            padre, text=texto, width=ancho, height=34, fg_color="transparent",
            border_width=1, text_color=("gray10", "gray90"), command=cmd,
        )

    def _crear_cabecera(self):
        cab = ctk.CTkFrame(self, fg_color="transparent")
        cab.grid(row=0, column=0, sticky="ew", padx=24, pady=(16, 4))
        cab.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(cab, text="PEs-HB panel", anchor="w",
                     font=ctk.CTkFont(size=22, weight="bold")).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(cab, text="LLPS prediction — build fort.8 and run the solver",
                     font=ctk.CTkFont(size=12), text_color="gray", anchor="w"
                     ).grid(row=1, column=0, sticky="w")

        b = ctk.CTkFrame(cab, fg_color="transparent")
        b.grid(row=0, column=1, rowspan=2, sticky="e")

        self.btn_cargar = self._boton_sec(b, "Load…", self.cargar_parametros, 80)
        self.btn_guardar = self._boton_sec(b, "Save…", self.guardar_parametros, 80)
        self.btn_preview = self._boton_sec(b, "Preview fort.8", self.vista_previa, 120)
        self.btn_reset = self._boton_sec(b, "Reset", self.restablecer_valores, 80)
        for w in (self.btn_cargar, self.btn_guardar, self.btn_preview, self.btn_reset):
            w.pack(side="left", padx=4)

        self.btn_stop = ctk.CTkButton(
            b, text="⏹ Abort", width=100, height=34,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COLOR_PELIGRO, hover_color=COLOR_PELIGRO_HOVER,
            state="disabled", command=self.detener_simulacion,
        )
        self.btn_stop.pack(side="left", padx=4)

        self.btn_ejecutar = ctk.CTkButton(
            b, text="▶ Run simulation", width=170, height=34,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COLOR_ACENTO, hover_color=COLOR_ACENTO_HOVER,
            command=self.iniciar_ejecucion,
        )
        self.btn_ejecutar.pack(side="left", padx=4)

    def _crear_rutas(self):
        t = ctk.CTkFrame(self, corner_radius=12)
        t.grid(row=1, column=0, sticky="ew", padx=24, pady=6)
        t.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(t, text="Executable", anchor="w").grid(row=0, column=0, sticky="w", padx=(16, 10), pady=(12, 4))
        ctk.CTkEntry(t, textvariable=self.var_exe, height=30).grid(row=0, column=1, sticky="ew", pady=(12, 4))
        self._boton_sec(t, "Browse…", self._elegir_exe, 90).grid(row=0, column=2, padx=(8, 16), pady=(12, 4))

        ctk.CTkLabel(t, text="Run folder", anchor="w").grid(row=1, column=0, sticky="w", padx=(16, 10), pady=(4, 4))
        self.entrada_dir = ctk.CTkEntry(t, textvariable=self.var_dir, height=30,
                                        placeholder_text="Folder where fort.8 is written and outputs appear")
        self.entrada_dir.grid(row=1, column=1, sticky="ew", pady=4)
        self.btn_dir = self._boton_sec(t, "Browse…", self._elegir_dir, 90)
        self.btn_dir.grid(row=1, column=2, padx=(8, 16), pady=4)

        ctk.CTkCheckBox(t, text="Use the executable's folder", variable=self.var_dir_exe,
                        command=self._actualizar_dir_estado
                        ).grid(row=2, column=1, sticky="w", pady=(2, 12))
        self.var_exe.trace_add("write", lambda *_: self._actualizar_dir_estado())

    def _crear_cuerpo(self):
        cuerpo = ctk.CTkScrollableFrame(self, corner_radius=14)
        cuerpo.grid(row=2, column=0, sticky="nsew", padx=24, pady=6)
        cuerpo.grid_columnconfigure((0, 1), weight=1, uniform="col")

        for i, (titulo, campos) in enumerate(SECCIONES):
            self._crear_tarjeta(cuerpo, titulo, campos).grid(
                row=i // 2, column=i % 2, sticky="nsew", padx=8, pady=8)

        fila = (len(SECCIONES) + 1) // 2
        tf = ctk.CTkFrame(cuerpo, corner_radius=12)
        tf.grid(row=fila, column=0, columnspan=2, sticky="ew", padx=8, pady=8)
        tf.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(tf, text="Initial guess line", anchor="w",
                     font=ctk.CTkFont(size=14, weight="bold")
                     ).grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 2))
        ctk.CTkLabel(tf, text="16. xmA/xmNa/xmB/xmCl (α and β) … — leave empty to use the reference values",
                     font=ctk.CTkFont(size=11), text_color="gray", anchor="w"
                     ).grid(row=1, column=0, sticky="ew", padx=16)
        self.entrada_final = ctk.CTkEntry(tf, height=32, placeholder_text="(reference values)")
        self.entrada_final.grid(row=2, column=0, sticky="ew", padx=16, pady=(6, 14))
        self.borde_normal = self.entrada_final.cget("border_color")

    def _crear_tarjeta(self, padre, titulo, campos):
        t = ctk.CTkFrame(padre, corner_radius=12)
        t.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(t, text=titulo, anchor="w", font=ctk.CTkFont(size=14, weight="bold")
                     ).grid(row=0, column=0, columnspan=2, sticky="ew", padx=16, pady=(14, 6))

        for fila, (num, etiqueta, clave, pista) in enumerate(campos, start=1):
            lbl = ctk.CTkLabel(t, text=f"{num}. {etiqueta}", font=ctk.CTkFont(size=12), anchor="w")
            lbl.grid(row=fila, column=0, sticky="w", padx=(16, 10), pady=5)
            e = ctk.CTkEntry(t, height=30, width=170, placeholder_text=pista)
            e.insert(0, VALORES_DEFECTO[clave])
            e.grid(row=fila, column=1, sticky="ew", padx=(0, 16), pady=5)
            self.entradas[clave] = e

        t.grid_rowconfigure(len(campos) + 1, minsize=10)
        return t

    def _crear_consola(self):
        marco = ctk.CTkFrame(self, fg_color="transparent")
        marco.grid(row=3, column=0, sticky="ew", padx=24, pady=(6, 14))
        marco.grid_columnconfigure(0, weight=1)

        self.consola = ctk.CTkTextbox(marco, height=170, corner_radius=12, state="disabled",
                                      font=ctk.CTkFont(family="Courier", size=12))
        self.consola.grid(row=0, column=0, columnspan=3, sticky="ew")

        self.lbl_estado = ctk.CTkLabel(marco, text="Idle", anchor="w", text_color="gray",
                                       font=ctk.CTkFont(size=11))
        self.lbl_estado.grid(row=1, column=0, sticky="w", pady=(4, 0))
        ctk.CTkButton(marco, text="Clear log", width=80, height=24, fg_color="transparent",
                      text_color=("gray20", "gray80"), command=self._limpiar_log
                      ).grid(row=1, column=1, sticky="e", pady=(4, 0))
        ctk.CTkButton(marco, text="Save log…", width=80, height=24, fg_color="transparent",
                      text_color=("gray20", "gray80"), command=self._guardar_log
                      ).grid(row=1, column=2, sticky="e", pady=(4, 0))

    # ---------------- small UI utilities ----------------
    def log(self, texto):
        self.consola.configure(state="normal")
        self.consola.insert("end", texto + "\n")
        self.consola.configure(state="disabled")
        self.consola.see("end")

    def _limpiar_log(self):
        self.consola.configure(state="normal")
        self.consola.delete("1.0", "end")
        self.consola.configure(state="disabled")

    def _guardar_log(self):
        ruta = filedialog.asksaveasfilename(defaultextension=".log", initialfile="pes_hb_run.log")
        if ruta:
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(self.consola.get("1.0", "end"))
            self.log(f"[OK] Log saved to {ruta}")

    def _elegir_exe(self):
        ruta = filedialog.askopenfilename(title="Select the PEs-HB executable",
                                          initialdir=os.path.dirname(self.var_exe.get()) or "~")
        if ruta:
            self.var_exe.set(ruta)

    def _elegir_dir(self):
        ruta = filedialog.askdirectory(title="Select run folder")
        if ruta:
            self.var_dir.set(ruta)

    def _actualizar_dir_estado(self):
        if self.var_dir_exe.get():
            self.var_dir.set(os.path.dirname(os.path.expanduser(self.var_exe.get())))
            self.entrada_dir.configure(state="disabled")
            self.btn_dir.configure(state="disabled")
        else:
            self.entrada_dir.configure(state="normal")
            self.btn_dir.configure(state="normal")

    def _set_ejecutando(self, si):
        estado_sec = "disabled" if si else "normal"
        for w in (self.btn_reset, self.btn_cargar):
            w.configure(state=estado_sec)
        self.btn_stop.configure(state="normal" if si else "disabled")
        self.btn_ejecutar.configure(state=estado_sec,
                                    text="⏳ Running…" if si else "▶ Run simulation")

    def _tick(self):
        if self.t_inicio is not None:
            s = int(time.time() - self.t_inicio)
            self.lbl_estado.configure(text=f"Running — {s // 60:02d}:{s % 60:02d}")
            self.after(1000, self._tick)

    # ---------------- values ----------------
    def _leer_valores(self):
        d = {c: (e.get().strip() or VALORES_DEFECTO[c]) for c, e in self.entradas.items()}
        d["linea_final"] = self.entrada_final.get().strip() or LINEA_FINAL_REFERENCIA
        return d

    def _aplicar_valores(self, d):
        for c, e in self.entradas.items():
            e.delete(0, "end")
            e.insert(0, d.get(c, VALORES_DEFECTO[c]))
        self.entrada_final.delete(0, "end")
        final = d.get("linea_final", "")
        if final and final.strip() != LINEA_FINAL_REFERENCIA.strip():
            self.entrada_final.insert(0, final.strip())

    def _marcar(self, claves_malas):
        for c, e in list(self.entradas.items()) + [("linea_final", self.entrada_final)]:
            e.configure(border_color=COLOR_ERROR_BORDE if c in claves_malas else self.borde_normal)

    def _validar_ui(self, datos):
        """Highlights bad fields. Returns True if it is OK to continue."""
        errores, avisos = validar(datos)
        self._marcar({c for c, _ in errores} | {c for c, _ in avisos})
        if errores:
            msg = "\n".join(f"• {c}: {m}" for c, m in errores)
            messagebox.showerror("Invalid input", f"Fix these fields first:\n\n{msg}")
            return False
        if avisos:
            msg = "\n".join(f"• {c}: {m}" for c, m in avisos)
            return messagebox.askyesno("Check input",
                                       f"Unexpected number of values:\n\n{msg}\n\nContinue anyway?")
        return True

    def restablecer_valores(self):
        self._aplicar_valores(VALORES_DEFECTO)
        self._marcar(set())
        self.log("Values reset to defaults.")

    def vista_previa(self):
        win = ctk.CTkToplevel(self)
        win.title("fort.8 preview")
        win.geometry("760x560")
        caja = ctk.CTkTextbox(win, font=ctk.CTkFont(family="Courier", size=12))
        caja.pack(fill="both", expand=True, padx=12, pady=12)
        caja.insert("1.0", generar_fort8(self._leer_valores()))
        caja.configure(state="disabled")
        win.after(50, win.lift)

    def guardar_parametros(self):
        ruta = filedialog.asksaveasfilename(
            title="Save parameters", defaultextension=".json",
            filetypes=[("Parameter set", "*.json"), ("Fortran input", "fort.8"), ("All", "*")])
        if not ruta:
            return
        datos = self._leer_valores()
        with open(ruta, "w", encoding="utf-8") as f:
            if ruta.endswith(".json"):
                json.dump(datos, f, indent=2)
            else:
                f.write(generar_fort8(datos))
        self.log(f"[OK] Parameters saved to {ruta}")

    def cargar_parametros(self):
        ruta = filedialog.askopenfilename(
            title="Load parameters (.json or fort.8)",
            filetypes=[("Parameter set / fort.8", "*.json fort.8 *.8"), ("All", "*")])
        if not ruta:
            return
        try:
            with open(ruta, encoding="utf-8") as f:
                texto = f.read()
            datos = json.loads(texto) if ruta.endswith(".json") else leer_fort8(texto)
        except Exception as e:
            messagebox.showerror("Load failed", f"{ruta}\n\n{e}")
            return
        self._aplicar_valores(datos)
        self._marcar(set())
        self.log(f"[OK] Loaded {ruta}")

    # ---------------- config ----------------
    def _cargar_config(self):
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def _guardar_config(self):
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump({
                    "ejecutable": self.var_exe.get(),
                    "directorio": self.var_dir.get(),
                    "usar_dir_exe": self.var_dir_exe.get(),
                    "parametros": self._leer_valores(),
                }, f, indent=2)
        except Exception:
            pass

    def _al_cerrar(self):
        if self.proceso and self.proceso.poll() is None:
            if not messagebox.askyesno("Simulation running", "A simulation is running. Abort it and quit?"):
                return
            self.detener_simulacion()
        self._guardar_config()
        self.destroy()

    # ---------------- execution ----------------
    def iniciar_ejecucion(self):
        # Read all widgets here, in the main thread (Tk is not thread-safe)
        datos = self._leer_valores()
        if not self._validar_ui(datos):
            return

        exe = os.path.expanduser(self.var_exe.get().strip())
        carpeta = os.path.expanduser(self.var_dir.get().strip()) or os.getcwd()

        if not os.path.isfile(exe):
            messagebox.showerror("Executable not found", exe)
            return
        if not os.access(exe, os.X_OK):
            messagebox.showerror("Not executable", f"{exe}\n\nTry: chmod +x \"{exe}\"")
            return
        os.makedirs(carpeta, exist_ok=True)

        self._guardar_config()
        self.abortado = False
        self._set_ejecutando(True)
        self.t_inicio = time.time()
        self._tick()
        threading.Thread(target=self._trabajador, args=(datos, exe, carpeta), daemon=True).start()

    def detener_simulacion(self):
        p = self.proceso
        if p and p.poll() is None:
            self.abortado = True
            try:
                if os.name == "posix":
                    os.killpg(p.pid, signal.SIGKILL)   # also kills any child processes
                else:
                    p.kill()
            except Exception as e:
                self.log(f"[Error] Could not stop the process: {e}")
        # The worker thread restores the buttons once the process is really gone

    def _trabajador(self, datos, exe, carpeta):
        put = self.cola.put
        ruta_input = os.path.join(carpeta, NOMBRE_INPUT)
        try:
            with open(ruta_input, "w", encoding="utf-8") as f:
                f.write(generar_fort8(datos))
            put(("log", f"[OK] Wrote {ruta_input}"))
        except Exception as e:
            put(("log", f"[Error] Could not write {ruta_input}: {e}"))
            put(("fin", None))
            return

        antes = {n: os.path.getmtime(os.path.join(carpeta, n)) for n in os.listdir(carpeta)}
        put(("log", f"Starting {exe}\n  in {carpeta}"))

        env = dict(os.environ, GFORTRAN_UNBUFFERED_ALL="1")  # live output from gfortran builds
        try:
            self.proceso = subprocess.Popen(
                [exe], cwd=carpeta, env=env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1, errors="replace",
                start_new_session=(os.name == "posix"),
            )
            for linea in self.proceso.stdout:
                put(("log", linea.rstrip()))
            self.proceso.wait()
            rc = self.proceso.returncode

            if self.abortado:
                put(("log", "\n[ABORTED] Simulation stopped by user."))
            elif rc == 0:
                put(("log", "[SUCCESS] Simulation finished."))
            else:
                put(("log", f"[Error] Exited with code {rc}"))
        except Exception as e:
            put(("log", f"[Error] During execution: {e}"))

        try:
            nuevos = sorted(n for n in os.listdir(carpeta)
                            if n != NOMBRE_INPUT and
                            os.path.getmtime(os.path.join(carpeta, n)) > antes.get(n, 0))
            if nuevos:
                put(("log", "Output files written: " + ", ".join(nuevos)))
        except Exception:
            pass
        put(("fin", None))

    def _vaciar_cola(self):
        """Drain worker messages in the main thread (batched for fast output)."""
        lineas = []
        try:
            while True:
                tipo, val = self.cola.get_nowait()
                if tipo == "log":
                    lineas.append(val)
                elif tipo == "fin":
                    if lineas:
                        self.log("\n".join(lineas))
                        lineas = []
                    dur = int(time.time() - self.t_inicio) if self.t_inicio else 0
                    self.t_inicio = None
                    self.lbl_estado.configure(text=f"Idle — last run {dur // 60:02d}:{dur % 60:02d}")
                    self._set_ejecutando(False)
        except queue.Empty:
            pass
        if lineas:
            self.log("\n".join(lineas))
        self.after(100, self._vaciar_cola)


if __name__ == "__main__":
    AplicacionFortran().mainloop()
