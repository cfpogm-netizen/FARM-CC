<!-- block:header -->
# Herd Health Report — {date}
Head count: {total_cows} cows · {healthy_count} healthy · {sick_count} concerned ({sick_pct}%)

<!-- block:status_good -->
✅ Good sanitary status: no sick cows and no active withdrawal period.

<!-- block:status_warning -->
⚠️ Needs attention: {sick_count} animal(s) ({sick_pct}% of the herd) sick or under active withdrawal.

<!-- block:status_critical -->
🚨 Critical situation: {sick_count} animal(s) ({sick_pct}% of the herd) concerned — veterinary intervention recommended.

<!-- block:sick_item_row -->
- Cow {cow_id}: {symptom} — treatment: {treatment}

<!-- block:vaccine_alert -->
> 💉 Vaccination to schedule for {vaccine_count} animal(s) (due: {vaccine_date}).
