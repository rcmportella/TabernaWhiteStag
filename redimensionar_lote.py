"""
redimensionar_lote.py
App para abrir múltiplas imagens PNG, redimensionar para 96x96 e salvar
sobrescrevendo os arquivos originais.
"""
import os
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image


class AppRedimensionar:
    def __init__(self, root):
        self.root = root
        self.root.title("Redimensionador em Lote — 96x96")
        self.root.geometry("600x450")
        self.root.resizable(False, False)

        # Caminho das imagens selecionadas
        self.arquivos = []

        # --- Interface ---
        titulo = tk.Label(root, text="Redimensionar PNGs para 96x96",
                          font=("Arial", 16, "bold"))
        titulo.pack(pady=10)

        subtitulo = tk.Label(
            root,
            text="Selecione as imagens. Elas serão redimensionadas e\n"
                 "salvas com o MESMO nome (sobrescrevendo os originais).",
            font=("Arial", 10), fg="#555")
        subtitulo.pack(pady=5)

        # Lista de arquivos
        frame_lista = tk.Frame(root)
        frame_lista.pack(pady=10, fill="both", expand=True, padx=20)

        scrollbar = tk.Scrollbar(frame_lista)
        scrollbar.pack(side="right", fill="y")

        self.lista = tk.Listbox(frame_lista, yscrollcommand=scrollbar.set,
                                font=("Consolas", 10))
        self.lista.pack(side="left", fill="both", expand=True)
        scrollbar.config(command=self.lista.yview)

        # Contador
        self.contador = tk.Label(root, text="Nenhuma imagem selecionada.",
                                 fg="#555", font=("Arial", 9))
        self.contador.pack(pady=5)

        # Botões
        frame_botoes = tk.Frame(root)
        frame_botoes.pack(pady=10)

        btn_selecionar = tk.Button(
            frame_botoes, text="Selecionar Imagens...", width=20,
            command=self.selecionar_imagens, bg="#4a90d9", fg="white",
            font=("Arial", 10, "bold"))
        btn_selecionar.grid(row=0, column=0, padx=5)

        btn_limpar = tk.Button(
            frame_botoes, text="Limpar Lista", width=15,
            command=self.limpar_lista, bg="#d9a04a", fg="white",
            font=("Arial", 10, "bold"))
        btn_limpar.grid(row=0, column=1, padx=5)

        self.btn_processar = tk.Button(
            frame_botoes, text="Redimensionar e Salvar", width=22,
            command=self.processar, bg="#4ad97a", fg="white",
            font=("Arial", 10, "bold"), state="disabled")
        self.btn_processar.grid(row=0, column=2, padx=5)

    def selecionar_imagens(self):
        arquivos = filedialog.askopenfilenames(
            title="Selecione as imagens PNG",
            filetypes=[("Imagens PNG", "*.png")],
        )
        if not arquivos:
            return
        for arq in arquivos:
            if arq not in self.arquivos:
                self.arquivos.append(arq)
                self.lista.insert("end", os.path.basename(arq))
        self.atualizar_contador()

    def limpar_lista(self):
        self.arquivos.clear()
        self.lista.delete(0, "end")
        self.atualizar_contador()

    def atualizar_contador(self):
        n = len(self.arquivos)
        if n == 0:
            self.contador.config(text="Nenhuma imagem selecionada.")
            self.btn_processar.config(state="disabled")
        else:
            self.contador.config(text=f"{n} imagem(ns) selecionada(s).")
            self.btn_processar.config(state="normal")

    def processar(self):
        if not self.arquivos:
            return

        # Confirmação
        resposta = messagebox.askyesno(
            "Confirmar",
            f"Deseja redimensionar {len(self.arquivos)} imagem(ns) para 96x96 "
            f"e SOBRESCREVER os arquivos originais?",
        )
        if not resposta:
            return

        sucesso = 0
        erros = []

        for caminho in self.arquivos:
            try:
                with Image.open(caminho) as img:
                    img = img.convert("RGBA")  # preserva transparência
                    img_redimensionada = img.resize((96, 96), Image.LANCZOS)
                    img_redimensionada.save(caminho, "PNG")
                sucesso += 1
            except Exception as e:
                erros.append(f"{os.path.basename(caminho)}: {e}")

        # Relatório final
        mensagem = f"{sucesso} imagem(ns) redimensionada(s) com sucesso."
        if erros:
            mensagem += "\n\nErros:\n" + "\n".join(erros[:10])
            if len(erros) > 10:
                mensagem += f"\n... e mais {len(erros) - 10}."
        messagebox.showinfo("Concluído", mensagem)

        # Limpa a lista após processar
        self.limpar_lista()


if __name__ == "__main__":
    root = tk.Tk()
    app = AppRedimensionar(root)
    root.mainloop()