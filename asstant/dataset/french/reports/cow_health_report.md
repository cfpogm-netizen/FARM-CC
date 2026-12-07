<!-- block:header -->
# Rapport de santé du troupeau — {date}
Effectif : {total_cows} vaches · {healthy_count} en bonne santé · {sick_count} concernées ({sick_pct} %)

<!-- block:status_good -->
✅ État sanitaire satisfaisant : aucune vache malade ni en délai d'attente actif.

<!-- block:status_warning -->
⚠️ À surveiller : {sick_count} animal(aux) ({sick_pct} % de l'effectif) en maladie ou délai d'attente actif.

<!-- block:status_critical -->
🚨 Situation critique : {sick_count} animal(aux) ({sick_pct} % de l'effectif) concernés — intervention vétérinaire recommandée.

<!-- block:sick_item_row -->
- Vache {cow_id} : {symptom} — traitement : {treatment}

<!-- block:vaccine_alert -->
> 💉 Vaccination à planifier pour {vaccine_count} animal(aux) (dates dues : {vaccine_date}).
