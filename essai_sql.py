from pathlib import Path
from core.llm import get_client
from core.generator import TextToSQL

ddl = Path("data/retail_schema.sql").read_text(encoding="utf-8")
bot = TextToSQL(get_client(), ddl, dialect="sqlite")

question = input("Ta question : ")
a = bot.ask(question)

if a.needs_clarification:
    print("\nQuestion de clarification :", a.clarification_question)
else:
    print("\nSQL :", a.sql)
    print(f"Valide : {a.valid} | langue : {a.langue} | essais : {a.attempts} | temps : {a.latency_s:.2f}s")
    if a.corrections:
        print("Erreurs corrigées en route :", a.corrections)
    for e in a.explanation:
        print(" -", e.get("part"), "->", e.get("meaning"))
    print("Résultat attendu :", a.expected_result)
    for h in a.assumptions:
        print("Hypothèse :", h)
    for w in a.warnings:
        print(w)
    for err in a.errors:
        print("Erreur :", err)