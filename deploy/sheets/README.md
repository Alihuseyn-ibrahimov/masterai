# Quiz nəticələri → Google Sheet

1. Cədvəldə **Extensions → Apps Script** açın, `results_webapp.gs`-in məzmununu yapışdırın.
2. **Project Settings → Script properties** → `SECRET` adlı xassə əlavə edin (uzun təsadüfi mətn).
3. **Deploy → New deployment → Web app**: *Execute as* = Me, *Who has access* = Anyone. Verilən `https://script.google.com/.../exec` ünvanını kopyalayın.
4. Serverin `/opt/masterai/.env` faylına yazın (sətir sonunda `#` şərh olmasın):
   `RESULTS_SHEET_WEBHOOK_URL=<exec ünvanı>` və `RESULTS_SHEET_SECRET=<eyni SECRET>`, sonra `systemctl restart masterai`.

Hər canlı sessiya bitəndə nəticə (faiz) tələbənin sətrinə və dərsin tarixinə yazılır. Siyahıda olmayan ad,
eyni adlı iki tələbə və cədvəldə olmayan tarix «Tanınmadı» vərəqinə düşür. İki eyni adlı tələbəni (məs. «Rüfət Məmmədov 1/2»)
skript yalnız tələbə adın sonuna da nömrəni yazsa ayırır.
