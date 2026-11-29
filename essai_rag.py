from core.rag import charger_cours, BaseConnaissances, EmbedderTransformer

print("Chargement du modèle (une seule fois)...")
base = BaseConnaissances(charger_cours("data/cours_sql.md"), EmbedderTransformer())
print("Prêt. Tape 'q' pour quitter.\n")

while True:
    question = input("Ta question : ").strip()
    if question.lower() in ("q", "quit", "exit"):
        break
    if not question:
        continue
    for r in base.chercher(question, k=3):
        print(f"{r.score:.2f}  {r.passage.titre}")
    print()