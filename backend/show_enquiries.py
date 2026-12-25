"""Print the saved enquiries. Run:  python backend\\show_enquiries.py"""
import db

db.init_db()
rows = db.list_enquiries()
if not rows:
    print("No enquiries yet.")
for r in rows:
    print(f"#{r['id']}  {r['created_at']}  [{r['status']}]")
    print(f"   {r['name']}  <{r['email']}>  {r['phone']}")
    print(f"   Business: {r['business'] or '-'}   Interested in: {r['interest'] or '-'}")
    print(f"   {r['message']}\n")
