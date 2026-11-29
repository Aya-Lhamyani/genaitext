from pathlib import Path
from core.exemples import BaseExemples
from core.rag import EmbedderTransformer

print("Chargement du modèle (une seule fois)...")
base = BaseExemples(Path("data/chroma"), EmbedderTransformer())
print(f"{base.taille()} exemples dans la base. Tape 'q' pour quitter.\n")

while True:
    question = input("Ta question : ").strip()
    if question.lower() in ("q", "quit", "exit"):
        break
    if not question:
        continue
    for e in base.chercher(question, k=3):
        print(f"\n{e.score:.2f} [{e.complexite}] {e.question}")
        print("    ", e.sql)
    print()