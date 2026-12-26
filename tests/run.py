import json
#!/usr/bin/env python3
"""Tests automatiques de « Sous le tapis » (depuis la 10.81).

Ouvre l'appli HORS LIGNE dans un navigateur sans fenêtre, chaque scénario dans
un profil vierge et jetable : aucune donnée réelle n'est lue ni touchée, rien
n'est envoyé à Firebase. À lancer avant chaque publication :

    python3 tests/run.py              # teste essai.html (le banc)
    python3 tests/run.py index.html   # teste l'appli publiée
    python3 tests/run.py complet      # + comparateur jumeaux index ↔ essai (≈ 20 min)
    SEUL=duel python3 tests/run.py    # seulement les scénarios dont le nom contient « duel »

Besoin : Python 3, le module playwright (pip install playwright) et Chrome
(chemin dans CHROME ci-dessous, sinon `playwright install chromium`).
Ajouter un scénario : une fonction async `t_nom(pg)` qui lève AssertionError
si quelque chose cloche ; elle est trouvée et lancée toute seule.
"""
import asyncio, os, sys, pathlib
from playwright.async_api import async_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
CHROME = os.environ.get("CHROME", "/usr/bin/google-chrome")

# --- petits outils ---------------------------------------------------------
async def js(pg, code, arg=None):
    return await pg.evaluate(code, arg)

async def texts(pg, sel):
    return await pg.evaluate("s => [...document.querySelectorAll(s)].map(e => e.innerText.replace(/\\s+/g, ' ').trim())", sel)

async def new_list(pg, title, memo=False):
    """Crée une liste (ou un mémo) et renvoie son identifiant."""
    return await js(pg, """([t, memo]) => { addCategory(t); const c = DATA[DATA.length - 1];
        if(memo) setCoursesList(c.id, true); renderAll(); return c.id; }""", [title, memo])

async def add_tasks(pg, cat_id, *titles):
    await js(pg, """([id, ts]) => { const c = DATA.find(x => x.id === id);
        ts.forEach(t => addQuickTask(c, t)); renderAll(); }""", [cat_id, list(titles)])

def check(cond, msg):
    if not cond: raise AssertionError(msg)

URGENT = "#urgentBanner .urgent-list li"
WAITING = "#waitingSection .item"

# --- scénarios -------------------------------------------------------------
async def t_ouverture(pg):
    check(await js(pg, "typeof DATA !== 'undefined' && typeof renderAll === 'function'"), "l'appli ne démarre pas")

async def t_cocher_compte(pg):
    c = await new_list(pg, "Maison")
    await add_tasks(pg, c, "Réparer la porte")
    avant = await js(pg, "getWeekDoneCount()")
    await pg.locator(f"#cat-{c} .item input[type=checkbox], #cat-{c} .item .check").first.click(force=True)
    await pg.wait_for_timeout(300)
    check(await js(pg, "getWeekDoneCount()") == avant + 1, "cocher n'ajoute pas 1 au compteur")
    await pg.reload(); await pg.wait_for_timeout(800)
    check(await js(pg, "getWeekDoneCount()") == avant + 1, "la coche est perdue au rechargement")

async def t_soleil_vers_programme(pg):
    """11.44 : le soleil de la case urgente et celui de la fenêtre de modification envoient au programme (et l'en retirent)."""
    c = await new_list(pg, "Jardin")
    await add_tasks(pg, c, "Tailler la haie", "Ramasser les feuilles")
    await js(pg, """([id]) => { overrides = loadOverrides(); const k = itemKey(id, 0); overrides[k] = Object.assign(overrides[k] || {}, { urgent: true });
        saveOverrides(overrides); renderAll(); }""", [c])
    u = pg.locator(URGENT, has_text="Tailler")
    await u.hover(); await u.locator(".urgent-actions .prog-btn").click(force=True); await pg.wait_for_timeout(300)
    check(await js(pg, "progList().map(p=>p.text)") == ["Tailler la haie"], "le soleil de la case urgente n'envoie pas au programme")
    check(any("Tailler" in t for t in await texts(pg, URGENT)), "au programme, elle doit rester dans la case urgente")
    u = pg.locator(URGENT, has_text="Tailler")
    await u.hover(); await u.locator(".urgent-actions .prog-btn").click(force=True); await pg.wait_for_timeout(300)
    check(await js(pg, "progList().length") == 0, "un second clic sur le soleil ne retire pas du programme")
    li = pg.locator(f"#cat-{c} .item", has_text="Ramasser")
    await li.locator(".item-title").dblclick(); await pg.wait_for_timeout(500)
    await pg.locator("li.item.editing .edit-prog").click(); await pg.locator("li.item.editing .edit-save").click(); await pg.wait_for_timeout(400)
    check(await js(pg, "progList().map(p=>p.text)") == ["Ramasser les feuilles"], "le soleil de la fenêtre de modification n'envoie pas au programme")
    li = pg.locator(f"#cat-{c} .item", has_text="Ramasser")
    await li.locator(".item-title").dblclick(); await pg.wait_for_timeout(500)
    check("active" in await pg.locator("li.item.editing .edit-prog").get_attribute("class"), "le soleil n'est pas allumé pour une tâche au programme")
    await pg.locator("li.item.editing .edit-egg").click(); await pg.locator("li.item.editing .edit-save").click(); await pg.wait_for_timeout(400)
    check(await js(pg, "progList().length") == 0, "mise en couvaison, elle doit sortir du programme")
    # 11.50 : la croix au survol retire du programme, la tâche reste dans sa liste
    await js(pg, "([id]) => { setProg(itemKey(id, 0), true); setProgOpen(true); renderAll(); }", [c])
    it = pg.locator("#progBand .prog-item", has_text="Tailler"); await it.hover(); await it.locator(".prog-x").click(); await pg.wait_for_timeout(300)
    check(await js(pg, "progList().length") == 0 and await pg.locator(f"#cat-{c} .item", has_text="Tailler").count() == 1, "la croix doit retirer du programme sans effacer la tâche")
    # 11.51 : un texte qui ne trouve rien devient une tâche de la première liste, mise au programme
    await js(pg, "setProgOpen(true); renderAll()")
    await pg.locator("#progBand .prog-input").first.click(); await pg.keyboard.type("Arroser le basilic"); await pg.wait_for_timeout(150)
    check(await pg.locator("#progBand .prog-opt-new").count() == 1, "sans tâche trouvée, le menu doit proposer d'en créer une")
    await pg.keyboard.press("Enter"); await pg.wait_for_timeout(300)
    check("Arroser le basilic" in await js(pg, "progList().map(p=>p.text)"), "Entrée sur un texte nouveau doit créer la tâche au programme")
    check(await js(pg, "(()=>{ const c = DATA[getCategoryOrder().find(i => DATA[i] && !isCategoryDeleted(DATA[i].id) && !isSideList(DATA[i].id))]; return getEffectiveItems(c).some(b => b.t === 'Arroser le basilic'); })()"), "la nouvelle tâche doit aller dans la première liste")
    # 11.48 : Échap dans le champ ferme le menu, pas la bande
    await js(pg, "setProgOpen(true); renderAll()")
    await pg.locator("#progBand .prog-more").click(); await pg.wait_for_timeout(600)
    await pg.locator("#progBand .prog-input").first.click(); await pg.keyboard.type("xyz"); await pg.keyboard.press("Escape"); await pg.wait_for_timeout(300)
    check(await js(pg, "progOpen") is True and await pg.locator("#progBand .prog-input").count() >= 1, "Échap ne doit pas refermer la bande")
    check(await pg.locator("#progBand .prog-sugg.on").count() == 0, "Échap doit fermer le menu")
    await pg.locator("#progBand .prog-input").first.click(); await pg.wait_for_timeout(200)
    check(await pg.locator("#progBand .prog-sugg.on").count() == 1, "après Échap, un clic dans le champ doit rouvrir le menu")

async def t_programme_glisser(pg):
    """11.53 : la poignée réordonne le programme (l'ordre tient au rechargement)."""
    c = await new_list(pg, "Courses")
    await add_tasks(pg, c, "Pain", "Lait", "Oeufs")
    await js(pg, "([id]) => { [0,1,2].forEach((i, n) => { overrides = loadOverrides(); const k = itemKey(id, i); overrides[k] = Object.assign(overrides[k] || {}, { prog: new Date(Date.now() - 9000 + n * 1000).toISOString(), progBy: myUid() || '' }); saveOverrides(overrides); }); setProgOpen(true); renderAll(); }", [c])
    avant = await js(pg, "progList().map(p=>p.text)")
    last = pg.locator("#progBand .prog-item").nth(2); first = pg.locator("#progBand .prog-item").nth(0)
    await last.hover(); h = await last.locator(".drag-handle").bounding_box(); f = await first.bounding_box()
    await pg.mouse.move(h["x"] + h["width"] / 2, h["y"] + 8); await pg.mouse.down()
    for k in range(1, 11):
        await pg.mouse.move(h["x"] + h["width"] / 2, h["y"] + 8 + (f["y"] + 3 - h["y"] - 8) * k / 10); await pg.wait_for_timeout(40)
    await pg.mouse.up(); await pg.wait_for_timeout(500)
    apres = await js(pg, "progList().map(p=>p.text)")
    check(apres == [avant[2], avant[0], avant[1]], f"la poignée ne réordonne pas le programme : {avant} -> {apres}")
    await pg.reload(); await pg.wait_for_timeout(900)
    check(await js(pg, "progList().map(p=>p.text)") == apres, "l'ordre du programme ne tient pas au rechargement")

async def t_ajout_fenetre(pg):
    """11.58 : le + ouvre la même fenêtre que la modification (liste masquée, même colonne) ; échéance et heure ne se
    chevauchent pas ; le soleil envoie la nouvelle tâche au programme ; un mémo aussi se vide pendant l'ajout."""
    ctx = await pg.context.browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    tel = await ctx.new_page()
    await tel.goto(pg.url); await tel.wait_for_timeout(1200)
    for p in (pg, tel):
        c = await new_list(p, "Bricolage")
        await add_tasks(p, c, "Poncer", "Huiler")
        m = await new_list(p, "Courses", memo=True)
        await add_tasks(p, m, "Pain", "Lait")
        await p.wait_for_timeout(300)
        await p.locator(f"#cat-{c} .add-btn").click(); await p.wait_for_timeout(600)
        check(await p.locator(f"#cat-{c} ul.items > li:visible").count() == 1, "pendant l'ajout, la liste doit disparaître")
        r = await js(p, """id => { const c = document.getElementById('cat-' + id), k = c.getBoundingClientRect();
            return [...c.querySelectorAll('.ef *')].filter(e => e.getBoundingClientRect().width).filter(e => e.getBoundingClientRect().right > k.right - 4 || e.getBoundingClientRect().left < k.left).length; }""", c)
        check(r == 0, f"le formulaire déborde de la case ({r} éléments)")
        await p.locator(f"#cat-{c} .add-title").fill("Vider la pharmacie")
        await p.locator(f"#cat-{c} .edit-prog").click(); await p.locator(f"#cat-{c} .add-save").click(); await p.wait_for_timeout(400)
        check(await js(p, "progList().map(p=>p.text)") == ["Vider la pharmacie"], "le soleil de l'ajout n'envoie pas au programme")
        check(await p.locator(f"#cat-{c} .item:visible").count() == 3, "après l'ajout, la liste doit revenir")
        await p.locator(f"#cat-{m} .add-btn").click(); await p.wait_for_timeout(500)
        check(await p.locator(f"#cat-{m} ul.items > li:visible").count() == 1, "pendant l'ajout, le mémo doit disparaître")
        d = await js(p, "id => { const f = document.querySelector('#cat-' + id + ' .ef').getBoundingClientRect().right; return Math.max(...[...document.querySelectorAll('#cat-' + id + ' .ef *')].map(e => e.getBoundingClientRect().right)) - f; }", m)
        check(d <= 1, f"la quantité dépasse du formulaire de {d:.0f} px")
        await p.locator(f"#cat-{m} .add-cancel").click(); await p.wait_for_timeout(300)
    await ctx.close()

async def t_formulaire_commun(pg):
    """11.59 : date en clair et sa croix ; heure et « avec » déjà enregistrés gardés, plus proposés ailleurs ; quantité
    avec unité (« 125g » tapé d'un coup, − / + par cran, quantité sans nombre gardée)."""
    c = await new_list(pg, "Bureau"); await add_tasks(pg, c, "Simple", "Rendez-vous")
    await js(pg, """id => { const i = getEffectiveItems(DATA.find(x => x.id === id)).findIndex(b => b.t === 'Rendez-vous'), k = itemKey(id, i); overrides = loadOverrides();
        overrides[k] = { due: '2027-03-04T10:30', who: 'Carlos' }; saveOverrides(overrides); renderAll(); }""", c)
    lit = lambda t: js(pg, """([id, t]) => { const cat = DATA.find(x => x.id === id), i = getEffectiveItems(cat).findIndex((b, i) => getEffective(itemKey(id, i), b).t === t);
        const e = getEffective(itemKey(id, i), getEffectiveItems(cat)[i]); return [e.due || '', e.who || '', e.q || '']; }""", t)
    ouvre = lambda t: pg.locator(f"#cat-{t[0]} .item", has_text=t[1]).locator(".item-text").dblclick()
    await ouvre((c, "Simple")); await pg.wait_for_timeout(400)
    check(await pg.locator(".editing .edit-due-time, .editing .edit-who").count() == 0, "heure et « avec » ne doivent plus être proposés")
    await js(pg, "() => { const d = document.querySelector('.editing .edit-due'); d.value = addDaysISO(todayISO(), 1); d.dispatchEvent(new Event('change')); }")
    check(await pg.locator(".editing .ef-txt").first.inner_text() == "Demain", "la date n'est pas écrite en clair")
    await pg.locator(".editing .ef-x").first.click()
    check(await js(pg, "document.querySelector('.editing .edit-due').value") == "", "la croix n'efface pas la date")
    await pg.locator(".editing .edit-cancel").click(); await pg.wait_for_timeout(300)
    await ouvre((c, "Rendez-vous")); await pg.wait_for_timeout(400)
    await pg.locator(".editing .edit-note").fill("au calme"); await pg.locator(".editing .edit-save").click(); await pg.wait_for_timeout(300)
    check((await lit([c, "Rendez-vous"]))[:2] == ["2027-03-04T10:30", "Carlos"], "l'heure ou le nom déjà enregistrés sont perdus")
    m = await new_list(pg, "Marché", memo=True); await add_tasks(pg, m, "Farine", "Sel")
    for saisie, clics, attendu in (("125g", 0, "125 g"), ("125 g", 1, "150 g"), ("130g", -1, "125 g"), ("3", 1, "4"), ("2 boîtes", 0, "2 boîtes"), ("2 boîte", 0, "2 boîtes"), ("1 boites", 0, "1 boîte"), ("1,5 bouteille", 0, "1,5 bouteille"), ("1 paquet", 1, "2 paquets"), ("2 paquets", -1, "1 paquet"), ("un peu", 0, "un peu"), ("", 0, "")):
        await ouvre((m, "Farine")); await pg.wait_for_timeout(350)
        q = pg.locator(".editing .courses-edit-qty"); u = pg.locator(".editing .ef-unit")
        if await u.is_visible(): await u.select_option("")
        await q.fill(saisie); await q.evaluate("e => e.blur()")
        if clics: await pg.locator(".editing .qty-step").nth(1 if clics > 0 else 0).click()
        await pg.locator(".editing .edit-save").click(); await pg.wait_for_timeout(250)
        v = (await lit([m, "Farine"]))[2]
        check(v == attendu, f"quantité « {saisie} » ({clics:+d}) : {v!r} au lieu de {attendu!r}")

async def t_un_seul_formulaire(pg):
    """11.59 : les réglages d'une liste prennent toute la case et ferment la tâche ouverte (et l'inverse)."""
    c = await new_list(pg, "Atelier"); await add_tasks(pg, c, "Poncer", "Huiler")
    card = f"#cat-{c}"
    await pg.locator(f"{card} .item-text").first.dblclick(); await pg.wait_for_timeout(350)
    await pg.locator(f"{card} .cat-title").dblclick(); await pg.wait_for_timeout(350)
    check(await pg.locator(".item.editing").count() == 0, "la tâche reste ouverte derrière les réglages")
    check(await pg.locator(f"{card} .item:visible").count() == 0, "les tâches doivent disparaître pendant les réglages")
    b = await pg.locator(f"{card} .cat-edit-actions").bounding_box()
    await pg.mouse.click(b["x"] + 20, b["y"] + b["height"] + 12); await pg.wait_for_timeout(250)
    check(await pg.locator(f"{card} .cat-title-input").count() == 1, "un clic dans le vide de la case ne doit pas fermer les réglages")
    await pg.locator(f"{card} .cat-title-input").fill("Établi"); await pg.locator(f"{card} .cat-edit-actions .edit-save").click(); await pg.wait_for_timeout(350)
    check(await pg.locator(f"{card} .cat-title").inner_text() in ("Établi", "ÉTABLI") and await pg.locator(f"{card} .item:visible").count() == 2, "nom non enregistré ou tâches pas revenues")

async def t_programme_iphone(pg):
    """11.53 : iPhone (pas de vibrate, doigt : voile « haptic ») : bande, +, −, case, tâche, titre réagissent au doigt."""
    ctx = await pg.context.browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    await ctx.add_init_script("delete Navigator.prototype.vibrate;")
    q = await ctx.new_page()
    try:
        await q.goto(pg.url.split("?")[0]); await q.wait_for_timeout(1000)
        c = await new_list(q, "Maison")
        await add_tasks(q, c, "Laver la voiture")
        await js(q, "([id]) => { setProg(itemKey(id, 0), true); setProgOpen(false); renderAll(); }", [c])
        async def tap(sel):
            bb = await q.locator(sel).first.bounding_box()
            await q.touchscreen.tap(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2); await q.wait_for_timeout(800)
        await tap("#progBand"); check(await js(q, "progOpen") is True, "iPhone : la bande ne s'ouvre pas")
        await tap("#progBand .prog-more"); check(await q.locator("#progBand .prog-input").count() == 1, "iPhone : le + ne marche pas")
        await tap("#progBand .prog-less"); check(await q.locator("#progBand .prog-input").count() == 0, "iPhone : le − ne marche pas")
        # 11.56 : un toucher montre les boutons (cachés sinon), un double-toucher ouvre le changement
        check(await js(q, "getComputedStyle(document.querySelector('#progBand .prog-actions')).opacity") == "0", "iPhone : les boutons du programme ne doivent pas rester visibles")
        bb = await q.locator("#progBand .prog-swap").first.bounding_box(); x, y = bb["x"] + 30, bb["y"] + bb["height"] / 2
        await q.touchscreen.tap(x, y); await q.wait_for_timeout(500)
        check(await q.locator("#progBand .prog-item.revealed").count() == 1 and await q.locator("#progBand .prog-field[data-key]").count() == 0, "iPhone : un toucher doit montrer les boutons, sans changer la tâche")
        await q.wait_for_timeout(500)
        await q.touchscreen.tap(x, y); await q.wait_for_timeout(120); await q.touchscreen.tap(x, y); await q.wait_for_timeout(600)
        check(await q.locator("#progBand .prog-field[data-key]").count() == 1, "iPhone : un double-toucher doit ouvrir le changement de tâche")
        await js(q, "progSwap = null; renderProgBand()"); await q.wait_for_timeout(300)
        await tap("#progBand .prog-check"); check(await js(q, "progList().map(p=>p.done)") == [True], "iPhone : la case ne coche pas")
        # 11.55 : « Une petite en passant ? » s'ouvre au doigt (le clic rejoué venait de la case, ignoré)
        await add_tasks(q, c, "Ranger le garage", "Trier les papiers", "Réparer la lampe")
        await js(q, "localStorage.removeItem(LUCKY_KEY); renderAll()")
        if await q.locator("#luckyLine:not([hidden]) .lucky-head").count():
            await tap("#luckyLine .lucky-head"); await q.wait_for_timeout(800)
            check(await q.locator("#luckyLine .lucky-opts").count() == 1, "iPhone : « Une petite en passant ? » ne s'ouvre pas")
        # 11.56 : le programme suit la ligne de liste telle que le navigateur la place (Safari ≠ Chrome) : on la décale de 20 px
        await q.add_style_tag(content=".category li.item input[type=checkbox]{ margin-left:-20px !important; }")
        await js(q, "renderAll()"); await q.wait_for_timeout(300)
        d = await js(q, """(() => { const li = document.querySelector('.category:not(.courses) li.item:not(.is-egg)'), pi = document.querySelector('#progBand .prog-item');
            const L = e => e.getBoundingClientRect().left, cat = li.closest('.category'), band = document.getElementById('progBand');
            const sw = pi.querySelector('.prog-swap'), tx = L(sw) + parseFloat(getComputedStyle(sw).paddingLeft);
            return [ (L(li.querySelector('input')) - L(cat)) - (L(pi.querySelector('.prog-check')) - L(band)),
                     (L(li.querySelector('.item-title')) - L(cat)) - (tx - L(band)),
                     (L(li.querySelector('.drag-handle')) - L(cat)) - (L(pi.querySelector('.drag-handle')) - L(band)) ]; })()""")
        check(all(abs(x) < 0.6 for x in d), f"iPhone : le programme ne suit pas l'alignement réel des listes (écarts {d})")
        await tap("#progBand .prog-lead"); check(await js(q, "progOpen") is False, "iPhone : le titre ne referme pas")
    finally:
        await ctx.close()

async def t_urgent_date_retire(pg):
    """11.37 : le triangle d'une tâche urgente par sa date la sort de l'urgence, tant que la date ne change pas."""
    c = await new_list(pg, "Factures")
    await add_tasks(pg, c, "Payer eau", "Payer gaz")
    await js(pg, """([id]) => { overrides = loadOverrides(); const d = addDaysISO(todayISO(), 1);
        [0,1].forEach(i => { const k = itemKey(id, i); overrides[k] = Object.assign(overrides[k] || {}, { due: d }); });
        saveOverrides(overrides); renderAll(); }""", [c])
    check(len(await texts(pg, URGENT)) == 2, "les deux tâches à J+1 devraient être urgentes")
    # depuis la liste
    li = pg.locator(f"#cat-{c} .item", has_text="Payer eau")
    await li.hover(); await li.locator(".urgent-btn").click(force=True); await pg.wait_for_timeout(300)
    check(not any("Payer eau" in t for t in await texts(pg, URGENT)), "le triangle de la liste ne retire pas l'urgence")
    check("item-urgent" not in await li.get_attribute("class"), "la tâche reste marquée urgente dans sa liste")
    # depuis la case urgente
    u = pg.locator(URGENT, has_text="Payer gaz")
    await u.hover(); await u.locator(".urgent-actions .urgent-btn").click(force=True); await pg.wait_for_timeout(300)
    check(len(await texts(pg, URGENT)) == 0, "le triangle de la case urgente ne retire pas l'urgence")
    await pg.reload(); await pg.wait_for_timeout(800)
    check(len(await texts(pg, URGENT)) == 0, "l'urgence revient au rechargement")
    # le jour de l'échéance, elle redevient urgente
    back = await js(pg, """([id]) => { const real = todayISO; todayISO = () => addDaysISO(real(), 1);
        const r = collectUrgentItems().length; todayISO = real; return r; }""", [c])
    check(back == 2, "le jour de l'échéance, les tâches devraient redevenir urgentes")
    # une nouvelle date proche la rend de nouveau urgente
    await js(pg, """([id]) => { overrides = loadOverrides(); const k = itemKey(id, 0);
        overrides[k].due = todayISO(); saveOverrides(overrides); renderAll(); }""", [c])
    check(any("Payer eau" in t for t in await texts(pg, URGENT)), "changer la date devrait recalculer l'urgence")

async def t_programme(pg):
    """17/12 : « Au programme » : bande principale, un champ (tâches urgentes), le + ; on y coche ; cochée, elle reste
    barrée jusqu'au lendemain ; pas faite, elle reste ; plus rien dans la case urgente ; le trèfle y envoie sa tâche."""
    B = "#progBand"
    c = await new_list(pg, "Maison")
    await add_tasks(pg, c, "Tondre", "Repeindre", "Ranger la cave", "Vider le grenier", "Laver les vitres")
    await js(pg, """([id]) => { try{ localStorage.removeItem('sltapis-programme-ouvert'); }catch(e){} setProgOpen(false);
        overrides = loadOverrides(); [0,1,2].forEach(i => { const k = itemKey(id, i);
        overrides[k] = Object.assign(overrides[k] || {}, { urgent: true }); }); saveOverrides(overrides); renderAll(); }""", [c])
    check(await pg.locator(f"{B} #luckyLine").is_visible() is False, "fermée, la bande ne doit montrer que « Au programme »")
    await pg.locator(B).click(); await pg.wait_for_timeout(700)
    check(await pg.locator(f"{B} .prog-input").count() == 1, "un seul champ de base")
    check(not await js(pg, "!!(document.activeElement && document.activeElement.classList.contains('prog-input'))"), "le champ ne doit pas prendre le curseur à l'ouverture")
    await pg.locator(f"{B} .prog-input").click(); await pg.wait_for_timeout(150)
    offre = await js(pg, "[...document.querySelectorAll('#progBand .prog-opt-text')].map(e=>e.textContent)")
    check(offre[:3] == ["Tondre", "Repeindre", "Ranger la cave"] and "Vider le grenier" in offre, f"le menu doit proposer toutes les tâches, les urgentes d'abord : {offre}")
    await pg.keyboard.type("tond"); await pg.keyboard.press("Enter"); await pg.wait_for_timeout(250)
    check(await pg.locator(f"{B} .prog-input").count() == 0, "pas de 2e champ d'office")
    await pg.locator(f"{B} .prog-more").click(); await pg.wait_for_timeout(600)
    # 11.49 : champ vide ajouté : le + devient un − qui le retire
    check(await pg.locator(f"{B} .prog-more.prog-less").count() == 1, "avec un champ vide ajouté, le + doit devenir un −")
    check(await js(pg, "!!(document.activeElement && document.activeElement.classList.contains('prog-input'))") and await pg.locator(f"{B} .prog-sugg.on").count() == 0, "après le +, le curseur doit être dans le champ, sans menu")
    await pg.locator(f"{B} .prog-less").click(); await pg.wait_for_timeout(600)
    check(await pg.locator(f"{B} .prog-input").count() == 0 and await pg.locator(f"{B} .prog-more:not(.prog-less)").count() == 1, "le − doit retirer le champ et rendre le +")
    await pg.locator(f"{B} .prog-more").click(); await pg.wait_for_timeout(600)
    w = await js(pg, """(()=>{ const t=document.querySelector('#progBand .prog-item .urgent-jump'), i=document.querySelector('#progBand .prog-input');
        return [t.getBoundingClientRect().left + parseFloat(getComputedStyle(t).paddingLeft), i.getBoundingClientRect().left + parseFloat(getComputedStyle(i).paddingLeft) + 1]; })()""")
    check(abs(w[0] - w[1]) < 0.5, f"le texte du champ n'est pas sur celui des tâches : {w}")
    await pg.locator(f"{B} .prog-input").fill("repein"); await pg.keyboard.press("Enter"); await pg.wait_for_timeout(250)
    check(await js(pg, "progList().map(p=>p.text)") == ["Tondre", "Repeindre"], "ordre ou contenu du programme")
    # plus rien dans la case urgente à cause du programme
    await js(pg, """([id]) => { overrides = loadOverrides(); [0,1,2].forEach(i => { overrides[itemKey(id, i)].urgent = false; }); saveOverrides(overrides); renderAll(); }""", [c])
    check(len(await texts(pg, URGENT)) == 0, "le programme ne doit pas remplir la case urgente")
    # changer / retirer d'un clic dans la carte
    await js(pg, """([id]) => { overrides = loadOverrides(); overrides[itemKey(id, 2)].urgent = true; saveOverrides(overrides); renderAll(); }""", [c])
    await pg.locator(f"{B} .prog-item", has_text="Tondre").locator(".prog-swap").click(); await pg.wait_for_timeout(250)
    await pg.locator(f"{B} .prog-input").fill("cave"); await pg.keyboard.press("Enter"); await pg.wait_for_timeout(250)
    check(await js(pg, "progList().map(p=>p.text)") == ["Repeindre", "Ranger la cave"], "le remplacement n'a pas marché")
    await pg.locator(f"{B} .prog-item", has_text="Ranger la cave").locator(".prog-swap").click(); await pg.wait_for_timeout(250)
    await pg.locator(f"{B} .prog-opt-remove").click(); await pg.wait_for_timeout(250)
    check(await js(pg, "progList().map(p=>p.text)") == ["Repeindre"], "« Retirer du programme » ne retire pas")
    await js(pg, """([id]) => { overrides = loadOverrides(); overrides[itemKey(id, 2)].urgent = false; saveOverrides(overrides); renderAll(); }""", [c])
    # le trèfle : un clic sur une proposition l'envoie en bas du programme ; revenir sur le choix l'en retire
    if await pg.locator("#luckyLine .lucky-head").count():
        await pg.locator("#luckyLine .lucky-head").click(); await pg.wait_for_timeout(2300)
        pick = await pg.locator("#luckyLine .lucky-opts .lucky-pick").first.text_content()
        await pg.locator("#luckyLine .lucky-opts .lucky-pick").first.click(); await pg.wait_for_timeout(300)
        pl = await js(pg, "progList().map(p=>p.text)")
        check(pl[-1] == pick.strip(), f"la tâche du trèfle n'est pas en bas du programme : {pl} / {pick}")
        check(await pg.locator("#luckyLine .lucky-opts .lucky-check").count() == 0, "le trèfle ne doit plus avoir de case à cocher")
        # la synchro fait revenir le choix en arrière : la tâche reste à sa place dans le trèfle
        order = await js(pg, "[...document.querySelectorAll('#luckyLine .lucky-opts .lucky-pick')].map(e=>e.textContent.trim())")
        await js(pg, "() => { const s = loadJSONKey(LUCKY_KEY, null); s.chosen = null; saveJSONKey(LUCKY_KEY, s); renderAll(); }")
        check(await js(pg, "[...document.querySelectorAll('#luckyLine .lucky-opts .lucky-pick')].map(e=>e.textContent.trim())") == order, "le trèfle a changé de propositions après un retour en arrière du choix")
        await js(pg, "() => { const s = loadJSONKey(LUCKY_KEY, null); s.keys = s.keys.slice().reverse(); saveJSONKey(LUCKY_KEY, s); renderAll(); }")
        check(await js(pg, "[...document.querySelectorAll('#luckyLine .lucky-opts .lucky-pick')].map(e=>e.textContent.trim())") == order, "gauche / droite du trèfle s'inversent quand l'ordre enregistré change")
        await js(pg, "() => { const s = loadJSONKey(LUCKY_KEY, null); s.chosen = " + json.dumps("") + " || null; saveJSONKey(LUCKY_KEY, s); }")
        await pg.locator("#luckyLine .lucky-opts .lucky-pick").first.click(); await pg.wait_for_timeout(300)
        other = await pg.locator("#luckyLine .lucky-opts .lucky-pick.dim").first.text_content()
        await pg.locator("#luckyLine .lucky-opts .lucky-pick.dim").first.click(); await pg.wait_for_timeout(300)
        pl = await js(pg, "progList().map(p=>p.text)")
        check(pl[-1] == other.strip() and pick.strip() not in pl, f"changer d'avis dans le trèfle doit remplacer, pas ajouter : {pl}")
        await js(pg, "document.querySelector('#luckyLine .lucky-head').click()"); await pg.wait_for_timeout(300)   # le fond de la tête (11.46 : le titre referme)
        check(await js(pg, "progList().map(p=>p.text)") == ["Repeindre"], "revenir sur le choix du trèfle doit le retirer du programme")
        await pg.locator("#luckyLine .lucky-head .lucky-lead").click(); await pg.wait_for_timeout(700)
        check(await pg.locator("#luckyLine .lucky-opts").count() == 0, "un clic sur « Une petite en passant ? » ouvert doit la refermer")
    # cocher dans le programme : barrée, gardée jusqu'au lendemain ; pas faite : reste
    await pg.locator(f"{B} .prog-more").click(); await pg.wait_for_timeout(500)
    await js(pg, """([id]) => { setProg(itemKey(id, 3), true); renderAll(); }""", [c])
    await pg.locator(f"{B} .prog-item", has_text="Repeindre").hover(); await pg.locator(f"{B} .prog-item", has_text="Repeindre").locator(".prog-check").click(force=True); await pg.wait_for_timeout(300)
    check(await js(pg, "([id]) => !!loadState()[itemKey(id,1)]", [c]), "la case du programme ne coche pas la tâche")
    check("done" in await pg.locator(f"{B} .prog-item", has_text="Repeindre").get_attribute("class"), "cochée, elle doit rester barrée")
    await js(pg, "() => { const r = todayISO; todayISO = () => addDaysISO(r(), 1); renderAll(); }")
    check(await js(pg, "progList().map(p=>p.text)") == ["Vider le grenier"], "le lendemain : la cochée sort, la pas faite reste")

async def t_programme_survol(pg):
    """17/12 : fermée, toute la bande « Au programme » est un bouton (halo au survol) ; ouverte, plus de halo."""
    B = "#progBand"
    c = await new_list(pg, "Bricolage")
    await add_tasks(pg, c, "Poncer", "Visser", "Peindre", "Coller", "Scier")
    await js(pg, "() => { setProgOpen(false); renderAll(); }")
    halo = lambda: js(pg, "getComputedStyle(document.getElementById('progBand')).boxShadow")
    await pg.mouse.move(5, 5); await pg.wait_for_timeout(300)
    repos = await halo()
    bb = await pg.locator(B).bounding_box()
    await pg.mouse.move(bb["x"] + bb["width"] - 30, bb["y"] + bb["height"] / 2); await pg.wait_for_timeout(300)
    check(await halo() != repos, "fermée, la bande doit s'illuminer au survol, partout")
    await pg.mouse.click(bb["x"] + bb["width"] - 30, bb["y"] + bb["height"] / 2); await pg.wait_for_timeout(700)
    check("open" in await pg.locator(B).get_attribute("class"), "un clic sur la bande doit l'ouvrir")
    await pg.mouse.move(bb["x"] + bb["width"] - 30, bb["y"] + 20); await pg.wait_for_timeout(300)
    check(await halo() == repos, "ouverte, la bande ne doit plus s'illuminer")
    await pg.locator(f"{B} .prog-head").click(); await pg.wait_for_timeout(700)
    check("closed" in await pg.locator(B).get_attribute("class"), "un clic sur « Au programme » doit la refermer")

async def t_urgent_triangle(pg):
    c = await new_list(pg, "Boulot")
    await add_tasks(pg, c, "Appeler le notaire")
    await js(pg, "k => { overrides = loadOverrides(); overrides[k] = Object.assign(overrides[k] || {}, { urgent:true }); saveOverrides(overrides); renderAll(); }", f"{c}:0")
    check(len(await texts(pg, URGENT)) == 1, "la tâche urgente n'est pas dans la case urgente")
    await pg.locator(URGENT + " .urgent-btn").first.click(force=True)
    await pg.wait_for_timeout(300)
    check(len(await texts(pg, URGENT)) == 0, "le triangle ne retire pas l'urgence")

async def t_en_cours_aller_retour(pg):
    c = await new_list(pg, "Papiers")
    await add_tasks(pg, c, "Envoyer le formulaire")
    avant = await js(pg, "getWeekDoneCount()")
    await js(pg, "k => sendToWaiting(k, '')", f"{c}:0")
    check(any("Envoyer le formulaire" in t for t in await texts(pg, WAITING)), "pas dans « En cours »")
    check(await js(pg, "getWeekDoneCount()") == avant + 1, "l'envoi en cours ne compte pas")
    check(len(await texts(pg, f"#cat-{c} .item")) == 0, "toujours visible dans sa liste")
    await js(pg, "k => bringBackFromWaiting(k)", f"{c}:0")
    check(len(await texts(pg, f"#cat-{c} .item")) == 1, "le retour dans la liste ne marche pas")

async def t_compteur_en_cours(pg):
    """11.60 : l'envoi compte ; cochée dans « En cours » (l'autre a clôturé) : non ; revenue dans sa liste puis cochée : oui."""
    c = await new_list(pg, "Dossiers")
    await add_tasks(pg, c, "Clôturée par l'autre", "Revenue", "Simple")
    n = lambda: js(pg, "[getWeekDoneCount(), collectDoneDates().dates.length]")
    k = await js(pg, "id => { const o = {}; getEffectiveItems(DATA.find(x => x.id === id)).forEach((b, i) => o[b.t] = itemKey(id, i)); return o; }", c)
    # envoyées il y a un mois
    await js(pg, """ks => { ks.forEach(k => sendToWaiting(k, ''));
        saveJSONKey(WAIT_LOG_KEY, waitLog().map(e => ({ ...e, on: addDaysISO(todayISO(), -30) }))); renderAll(); }""", [k["Clôturée par l'autre"], k["Revenue"]])
    check(await n() == [0, 2], f"envois anciens : {await n()}")
    await js(pg, "k => { bringBackFromWaiting(k); setDone(k, true); renderAll(); }", k["Revenue"])
    check(await n() == [1, 3], f"revenue puis cochée, elle doit compter : {await n()}")
    await js(pg, "k => { setDone(k, true); renderAll(); }", k["Clôturée par l'autre"])
    check(await n() == [1, 3], f"cochée dans « En cours », elle ne doit pas compter : {await n()}")
    await js(pg, "k => { setDone(k, true); renderAll(); }", k["Simple"])
    check(await n() == [2, 4], f"tâche simple : {await n()}")
    # parties à la corbeille, liste comprise : rien ne change
    await js(pg, "() => { purgeCheckedBefore(addDaysISO(todayISO(), 7)); renderAll(); }")
    check(await n() == [2, 4], f"après la purge : {await n()}")
    await js(pg, "id => { deleteCategory(id); renderAll(); }", c)
    check(await n() == [2, 4], f"liste supprimée : {await n()}")

async def t_relance_rentre(pg):
    c = await new_list(pg, "Suivis")
    await add_tasks(pg, c, "Relancer la banque", "Attendre le devis")
    await js(pg, """id => { sendToWaiting(id + ':0', addDaysISO(todayISO(), 7)); sendToWaiting(id + ':1', addDaysISO(todayISO(), 7));
        overrides = loadOverrides(); overrides[id + ':0'].relance = todayISO(); saveOverrides(overrides); renderAll(); }""", c)
    await pg.wait_for_timeout(300)
    liste = await texts(pg, f"#cat-{c} .item")
    check(len(liste) == 1 and await texts(pg, f"#cat-{c} .item .status-relance"), f"la relance du jour n'est pas rentrée dans sa liste : {liste}")
    check(len(await texts(pg, URGENT)) == 1, "la relance du jour n'est pas urgente")
    check(any("Attendre le devis" in t for t in await texts(pg, WAITING)), "une relance future a quitté « En cours »")
    await pg.locator(URGENT + " .urgent-btn").first.click(force=True)
    await pg.wait_for_timeout(300)
    check(len(await texts(pg, URGENT)) == 0, "le triangle ne rend pas la relance non urgente")
    check(len(await texts(pg, f"#cat-{c} .item .status-relance")) == 0, "l'étiquette Relance reste")
    avant = await js(pg, "getWeekDoneCount()")
    await js(pg, "k => sendToWaiting(k, addDaysISO(todayISO(), 14))", f"{c}:0")
    check(await js(pg, "getWeekDoneCount()") == avant + 1, "le renvoi en cours ne compte pas")
    check(len(await texts(pg, f"#cat-{c} .item")) == 0, "renvoyée, elle reste dans sa liste")

async def t_memo_detail(pg):
    c = await new_list(pg, "Courses", memo=True)
    await js(pg, "id => { addCoursesQuick(DATA.find(x => x.id === id), 'Pain\\nLait x2\\nPâtes fraîches de chez le traiteur du coin'); renderAll(); }", c)
    items = f"#cat-{c} .courses-item"
    check(len(await texts(pg, items)) == 3, "les 3 articles ne sont pas là")
    for i, valider in enumerate(["enter", "save", "outside"]):
        await pg.locator(f"{items}:not(.editing) .item-text").nth(i).dblclick()
        await pg.wait_for_timeout(250)
        note = pg.locator(".courses-edit-note")
        await note.click(); await note.type("bio")
        if valider == "enter": await pg.keyboard.press("Enter")
        elif valider == "save": await pg.locator(".courses-item.editing .edit-save").click()
        else: await pg.mouse.click(5, 5)
        await pg.wait_for_timeout(300)
        n = len(await texts(pg, items))
        check(n == 3, f"modifier le détail ({valider}) donne {n} articles au lieu de 3")
    t = await texts(pg, items)
    check("bio" in t[0] and "bio" in t[1], f"le détail n'est pas enregistré : {t}")
    check("bio" not in t[2], "un clic à côté devrait annuler")
    ombre = await js(pg, "s => getComputedStyle(document.querySelector(s)).boxShadow", items + ":first-child")
    check("inset" in ombre, "le filet au-dessus du premier article a disparu")

async def t_effacer_tache(pg):
    c = await new_list(pg, "Brouillon")
    await add_tasks(pg, c, "A", "B")
    await pg.locator(f"#cat-{c} .item .delete-btn").first.click(force=True)
    await pg.wait_for_timeout(300)
    check(len(await texts(pg, f"#cat-{c} .item")) == 1, "effacer une tâche ne marche pas")

async def t_supprimer_liste_pleine(pg):
    """11.19 : « Supprimer la liste » dans la fenêtre de modification, liste pleine ; un seul ⌘Z remet tout."""
    autre = await new_list(pg, "Autre")
    await add_tasks(pg, autre, "Ne pas toucher")
    c = await new_list(pg, "À jeter")
    await add_tasks(pg, c, "Faite", "Urgente", "Partie", "Simple")
    keys = await js(pg, "id => getEffectiveItems(DATA.find(x => x.id === id)).map((b, i) => [b.t, id + ':' + i])", c)
    k = dict(keys)
    await js(pg, """k => { overrides = loadOverrides(); overrides[k.Urgente] = Object.assign(overrides[k.Urgente] || {}, { urgent:true });
        saveOverrides(overrides); sendToWaiting(k.Partie, ''); renderAll(); }""", k)
    await pg.locator(f'#cat-{c} li[data-key="{k["Faite"]}"] input[type=checkbox], #cat-{c} li[data-key="{k["Faite"]}"] .check').first.click(force=True)
    await pg.wait_for_timeout(300)
    avant = await js(pg, "getWeekDoneCount()")
    corb = await js(pg, "loadJSONKey(TRASH_KEY, []).length")
    check(len(await texts(pg, URGENT)) == 1 and len(await texts(pg, WAITING)) == 1, "préparation ratée")
    await js(pg, "id => { editingCategoryTitle = id; renderAll(); }", c)
    b = pg.locator(f"#cat-{c} .cat-remove")
    await b.click()
    t = await b.inner_text()
    check("4 tâches" in t, f"le premier clic doit annoncer ce qui sera effacé : {t!r}")
    check(await pg.locator(f"#cat-{c}").count() == 1, "le premier clic a déjà supprimé")
    await b.click(); await pg.wait_for_timeout(300)
    check(await pg.locator(f"#cat-{c}").count() == 0, "la liste est toujours là")
    check(len(await texts(pg, URGENT)) == 0, "sa tâche urgente reste dans la case urgente")
    check(len(await texts(pg, WAITING)) == 0, "sa tâche en cours reste dans « En cours »")
    check(await js(pg, "loadJSONKey(TRASH_KEY, []).length") == corb + 1, "la tâche faite n'est pas partie à la corbeille")
    check(await js(pg, "getWeekDoneCount()") == avant - 1, "compteur : seule la tâche en cours devait être décomptée (comme sa croix)")
    check(len(await texts(pg, f"#cat-{autre} .item")) == 1, "une autre liste a été touchée")
    await pg.keyboard.press("Control+z"); await pg.wait_for_timeout(400)
    check(await pg.locator(f"#cat-{c}").count() == 1, "⌘Z ne remet pas la liste")
    check(len(await texts(pg, f"#cat-{c} .item")) == 3, "⌘Z ne remet pas ses tâches")
    check(len(await texts(pg, URGENT)) == 1 and len(await texts(pg, WAITING)) == 1, "⌘Z ne remet pas l'urgente ou l'en cours")
    check(await js(pg, "getWeekDoneCount()") == avant, "⌘Z ne remet pas le compteur")
    check(await js(pg, "loadJSONKey(TRASH_KEY, []).length") == corb, "⌘Z ne vide pas la corbeille de ce qu'elle avait reçu")
    # mémo : articles effacés, jamais à la corbeille ; liste vide : un seul clic
    m = await new_list(pg, "Courses", memo=True)
    await js(pg, "id => { addCoursesQuick(DATA.find(x => x.id === id), 'Pain\\nLait'); editingCategoryTitle = id; renderAll(); }", m)
    b = pg.locator(f"#cat-{m} .cat-remove")
    await b.click()
    check("2 articles" in await b.inner_text(), "mémo : mauvaise annonce")
    await b.click(); await pg.wait_for_timeout(300)
    check(await pg.locator(f"#cat-{m}").count() == 0, "le mémo est toujours là")
    check(await js(pg, "loadJSONKey(TRASH_KEY, []).length") == corb, "un article de mémo est parti à la corbeille")
    v = await new_list(pg, "Vide")
    await js(pg, "id => { editingCategoryTitle = id; renderAll(); }", v)
    await pg.locator(f"#cat-{v} .cat-remove").click(); await pg.wait_for_timeout(300)
    check(await pg.locator(f"#cat-{v}").count() == 0, "une liste vide doit partir d'un seul clic")

async def t_copier_recoller(pg):
    """11.20 : « Copier » sans le titre ; recollé, l'œuf reste un œuf et l'urgente reste urgente."""
    c = await new_list(pg, "Source")
    await add_tasks(pg, c, "Simple", "Pressée")
    await js(pg, """id => { const c = DATA.find(x => x.id === id); insertItem(c, { t:"Couvée 1", egg:true }); insertItem(c, { t:"Couvée 2", egg:true });
        overrides = loadOverrides(); const k = getEffectiveItems(c).findIndex(b => b.t === "Pressée");
        overrides[id + ':' + k] = { urgent:true }; saveOverrides(overrides); renderAll(); }""", c)
    txt = await js(pg, "id => catTasksText(DATA.find(x => x.id === id)).join('\\n')", c)
    check("Source" not in txt, f"le titre est dans la copie : {txt!r}")
    check("[œuf]" in txt, f"les œufs ne sont pas marqués : {txt!r}")
    d = await new_list(pg, "Destination")
    got = await js(pg, """([id, txt]) => { const c = DATA.find(x => x.id === id); addPastedTasks(c, splitPastedTasks(txt)); renderAll();
        return getCatOrder(c).map(i => { const b = getEffectiveItems(c)[i]; return [b.t, !!b.egg, !!b.urgent]; }); }""", [d, txt])
    check([g[0] for g in got if g[1]] == ["Couvée 1", "Couvée 2"], f"œufs mal recollés : {got}")
    check(any(g[0] == "Pressée" and g[2] for g in got), f"l'urgente n'est plus urgente : {got}")
    check(all("[" not in g[0] for g in got), f"une marque est restée dans le texte : {got}")
    check(len(got) == 4, f"il devrait y avoir 4 tâches : {got}")

# --- 11.6 : cases fermées ---------------------------------------------------
async def t_case_entrouverte_se_referme(pg):
    """Bug 11.5 : une case redessinée juste après la sortie de la souris restait entrouverte."""
    c = await new_list(pg, "Courses", memo=True)
    await js(pg, "id => { const x = DATA.find(y => y.id === id); for(let i = 0; i < 12; i++) addQuickTask(x, 'Article ' + i); DATA.forEach(y => setFolded(y.id, true)); renderAll(); }", c)
    await pg.wait_for_timeout(400)
    b = await pg.locator(f"#cat-{c}").bounding_box()
    await pg.mouse.move(b["x"] + b["width"] / 2, b["y"] + 15, steps=4); await pg.wait_for_timeout(900)
    check(await js(pg, "id => document.getElementById('cat-' + id).classList.contains('peek')", c), "la case ne s'entrouvre pas au survol")
    await pg.mouse.move(5, 5, steps=2)
    await js(pg, "id => { addQuickTask(DATA.find(y => y.id === id), 'venu de la synchro'); renderAll(); }", c)
    await pg.wait_for_timeout(2500)
    check(not await js(pg, "id => document.getElementById('cat-' + id).classList.contains('peek')", c), "redessinée pendant le temps de grâce, la case reste entrouverte")

async def t_saisie_rapide_case_fermee(pg):
    """11.6 : une tâche ajoutée par la saisie rapide d'une liste fermée la laisse fermée (seule la bulle augmente)."""
    c = await new_list(pg, "Maison")
    await add_tasks(pg, c, "Trier la cave")
    await js(pg, "id => { setFolded(id, true); renderAll(); }", c)
    await pg.wait_for_timeout(300)
    await pg.locator(f"#cat-{c} .cat-quick").click(force=True)
    await pg.keyboard.type("Changer l'ampoule"); await pg.keyboard.press("Enter")
    await pg.wait_for_timeout(500)
    check(await js(pg, "id => isFolded(id)", c), "la liste fermée s'est rouverte (punaisée)")
    check(await js(pg, "id => JSON.stringify(DATA.find(x => x.id === id)).includes(\"Changer l'ampoule\")", c) or "Changer l'ampoule" in " ".join(await texts(pg, f"#cat-{c} .item")), "la tâche n'est pas ajoutée")

# --- 11.1 : fluidité (rien de tout ça ne doit changer ce qu'on voit) ----------
async def _tel(pg):
    """Un téléphone (écran tactile, pas de survol) sur la même page, profil jetable."""
    ctx = await pg.context.browser.new_context(viewport={"width": 390, "height": 700}, has_touch=True, is_mobile=True)
    await ctx.route("**/*gstatic.com/**", lambda r: r.abort())
    tel = await ctx.new_page(); errs = []
    tel.on("pageerror", lambda e: errs.append(str(e)))
    await tel.goto(pg.url); await tel.wait_for_timeout(1200)
    return ctx, tel, errs

async def _doigt(cdp, kind, x=None, y=None):
    pts = [] if kind == "touchEnd" else [{"x": x, "y": y, "id": 1}]
    await cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": pts})

async def t_glisser_au_doigt(pg):
    """Appui tenu sur la poignée : la tâche est saisie, la page ne défile pas, la tâche change de place.
    Sans appui tenu : la page défile et rien n'est saisi (10.35). Depuis la 11.1, l'écouteur qui bloque
    le défilement est sur les poignées, plus sur toute la page."""
    ctx, tel, errs = await _tel(pg)
    try:
        c = await new_list(tel, "Longue")
        await add_tasks(tel, c, *[f"Tâche {i}" for i in range(1, 31)])
        await tel.wait_for_timeout(300)
        cdp = await ctx.new_cdp_session(tel)
        ordre = lambda: tel.evaluate("id => [...document.querySelectorAll(`#cat-${id} .item .item-title`)].map(e => e.textContent.trim()).slice(0, 6)", c)
        avant = await ordre()
        grip = tel.locator(f"#cat-{c} .item .drag-handle").nth(1)
        await grip.evaluate("e => e.scrollIntoView({ block: 'center' })"); await tel.wait_for_timeout(300)
        bb = await grip.bounding_box(); x, y = bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2
        y0 = await js(tel, "scrollY")
        # 1) appui tenu puis glissé vers le bas
        await _doigt(cdp, "touchStart", x, y); await tel.wait_for_timeout(450)
        check(await js(tel, "!!dragState"), "l'appui tenu sur la poignée ne saisit pas la tâche")
        for k in range(1, 13):
            await _doigt(cdp, "touchMove", x, y + k * 10); await tel.wait_for_timeout(30)
        await tel.wait_for_timeout(200)
        check(abs(await js(tel, "scrollY") - y0) < 2, "la page défile pendant qu'on glisse une tâche au doigt")
        await _doigt(cdp, "touchEnd"); await tel.wait_for_timeout(500)
        check(not await js(tel, "!!dragState"), "le glisser ne se termine pas au lever du doigt")
        apres = await ordre()
        check(apres != avant and sorted(apres) == sorted(avant), f"la tâche glissée au doigt n'a pas changé de place : {avant} → {apres}")
        # 2) sans appui tenu : c'est un défilement ordinaire
        bb = await grip.bounding_box(); x, y = bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2
        y0 = await js(tel, "scrollY")
        await _doigt(cdp, "touchStart", x, y)
        for k in range(1, 13):
            await _doigt(cdp, "touchMove", x, y - k * 12); await tel.wait_for_timeout(16)
        check(not await js(tel, "!!dragState"), "un balayage sur la poignée saisit la tâche")
        await _doigt(cdp, "touchEnd"); await tel.wait_for_timeout(400)
        check(await js(tel, "scrollY") > y0 + 40, "balayer l'écran depuis une poignée ne fait plus défiler la page")
        check(not errs, "erreur JavaScript : " + "; ".join(errs[:3]))
    finally:
        await ctx.close()

async def t_tapis_au_clic(pg):
    """Le tapis n'est plus dessiné d'office (11.1) : au doigt, rien n'est préparé avant le clic ;
    le clic le déroule quand même, un second l'enroule."""
    ctx, tel, errs = await _tel(pg)
    try:
        c = await new_list(tel, "Tapis")
        await add_tasks(tel, c, "Une", "Deux")
        await tel.wait_for_timeout(3600)   # avant la 11.1 : préparé 3 s après l'ouverture
        check(await js(tel, "document.querySelector('.tapis-box canvas').width") <= 300, "le tapis est dessiné d'office sur téléphone")
        await tel.locator("header .eyebrow").click()
        await tel.wait_for_function("document.body.classList.contains('tapis-down') && document.querySelector('.tapis-box canvas').width > 300", timeout=15000)
        await tel.wait_for_timeout(2600)
        check(await js(tel, "getComputedStyle(document.querySelector('.tapis-box')).display") == "block", "le tapis ne se déroule pas")
        check("inset(0" in await js(tel, "document.querySelector('.tapis-box').style.clipPath") and await js(tel, "parseFloat(document.querySelector('.tapis-box').style.clipPath.split(' ')[2])") < 1, "le tapis ne se déroule pas jusqu'en bas")
        await tel.locator(".tapis-box").click(position={"x": 40, "y": 60}); await tel.wait_for_timeout(2600)
        check(await js(tel, "getComputedStyle(document.querySelector('.tapis-box')).display") == "none", "le tapis ne s'enroule pas")
        check(not errs, "erreur JavaScript : " + "; ".join(errs[:3]))
    finally:
        await ctx.close()

async def t_duel_au_repos(pg):
    """Le duel au repos n'est plus redessiné quand il est hors de l'écran (11.1), l'est de nouveau dès
    qu'il y revient, et toujours pendant un coup."""
    await js(pg, """() => { const n = { n: 0 }; window.__dessins = n; const f = CanvasRenderingContext2D.prototype.clearRect;
        CanvasRenderingContext2D.prototype.clearRect = function(){ if(this.canvas.classList.contains('duel-cv')) n.n++; return f.apply(this, arguments); }; }""")
    for i in range(10):   # assez de listes pour que le duel (créé en dernier, donc en bas) soit loin du haut de la page
        c = await new_list(pg, f"Liste {i}")
        await add_tasks(pg, c, *[f"Tâche {k}" for k in range(8)])
    await pg.locator(".add-category-btn").click(); await pg.locator(".nl-duel").click(); await pg.wait_for_timeout(800)
    cv = pg.locator(".duel-cv").first
    await cv.evaluate("e => e.scrollIntoView({ block: 'center' })"); await pg.wait_for_timeout(600)
    a = await js(pg, "__dessins.n"); await pg.wait_for_timeout(500); b = await js(pg, "__dessins.n")
    check(b - a > 10, f"le duel à l'écran n'est pas redessiné ({b - a} dessins en 0,5 s)")
    await js(pg, "scrollTo(0, 0)"); await pg.wait_for_timeout(600)
    loin = await cv.evaluate("e => { const r = e.getBoundingClientRect(); return r.bottom < -300 || r.top > innerHeight + 300; }")
    check(loin, "le test n'arrive pas à sortir le duel de l'écran")
    a = await js(pg, "__dessins.n"); await pg.wait_for_timeout(600); b = await js(pg, "__dessins.n")
    check(b - a <= 1, f"le duel hors de l'écran est encore redessiné ({b - a} dessins en 0,6 s)")
    await cv.evaluate("e => e.scrollIntoView({ block: 'center' })"); await pg.wait_for_timeout(600)
    a = await js(pg, "__dessins.n"); await pg.wait_for_timeout(500); b = await js(pg, "__dessins.n")
    check(b - a > 10, f"revenu à l'écran, le duel n'est plus redessiné ({b - a} dessins en 0,5 s)")
    # un coup lancé puis la page qui file ailleurs : le vol continue (le coup se termine)
    await pg.locator(".d-lancer").first.click(force=True); await pg.wait_for_timeout(150)
    await js(pg, "scrollTo(0, 0)")
    await pg.wait_for_timeout(300)
    a = await js(pg, "__dessins.n"); await pg.wait_for_timeout(400); b = await js(pg, "__dessins.n")
    check(b - a > 5, "hors de l'écran, un coup en vol n'avance plus")
    await pg.wait_for_function("!Duel.etat().busy", timeout=12000)

async def t_duel_mot(pg):
    """11.61 : un mot part avec le coup ; l'autre ne le voit (bulle) qu'en découvrant le coup ; il s'en va au coup suivant."""
    await pg.locator(".add-category-btn").click(); await pg.locator(".nl-duel").click(); await pg.wait_for_timeout(600)
    await js(pg, """() => { window.__u = 'u1'; myUid = () => __u; listPeople = () => ['u1', 'u2'].filter(u => u !== __u); listOwnerUid = () => 'u1';
        personName = u => u; personInitials = u => u; canRemoveTask = () => true; window.__c = DATA.find(x => isDuelList(x.id));
        window.__txt = []; const f = CanvasRenderingContext2D.prototype.fillText;
        CanvasRenderingContext2D.prototype.fillText = function(t){ __txt.push(String(t)); return f.apply(this, arguments); };
        insertItem(__c, { t: 'nouvelle partie', duel: 'partie', seed: 11, g: 380, vent: 10, trou: 22, decor: 'pignons' }); renderAll(); }""")
    async def bulle():
        await js(pg, "__txt.length = 0"); await pg.wait_for_timeout(250)
        return await js(pg, "__txt.includes('Coucou')")
    mot = pg.locator(".d-mot").first
    fini = lambda: pg.wait_for_function("!Duel.etat().busy", timeout=15000)
    check(not await mot.is_visible(), "le champ est là avant le 1er coup (place des faisans)")
    await js(pg, "() => { insertItem(__c, { t: 'x', a: 70, v: 40, o: 'roue', at: 1, by: 'u1' }); insertItem(__c, { t: 'x', a: 60, v: 45, o: 'roue', at: 2, by: 'u2', m: 'Coucou' }); renderAll(); }")
    await pg.wait_for_timeout(300)
    check(not await bulle(), "le mot se voit avant d'avoir découvert le coup")
    await pg.locator(".d-go").first.click(force=True); await pg.wait_for_timeout(500)
    check(await bulle(), "pas de bulle en découvrant le coup")
    await fini(); await pg.wait_for_timeout(300)
    check(await bulle(), "la bulle a disparu après le coup")
    check(await mot.is_visible(), "pas de champ à son tour")
    await mot.fill("  Et toc !  "); await mot.press("Enter")
    check(await js(pg, "getEffectiveItems(__c).length") == 4, "Entrée dans le mot a lancé le coup")   # 2 débuts de partie + 2 coups
    await js(pg, "() => { document.querySelector('.d-angle').value = 70; document.querySelector('.d-vitesse').value = 40; }")
    await pg.locator(".d-lancer").first.click(force=True); await pg.wait_for_timeout(300)
    check(await js(pg, "getEffectiveItems(__c).slice(-1)[0].m") == "Et toc !", "le mot n'est pas parti avec le coup")
    check(not await bulle(), "l'ancienne bulle reste après le coup suivant")
    await fini(); await pg.wait_for_timeout(300)
    check(await mot.input_value() == "" and not await mot.is_visible(), "le champ n'est pas vidé ou reste hors de son tour")

async def t_decalage_telephone(pg):
    """11.26 : au téléphone, le contenu des cases glisse de --ph-dx vers la gauche ; le champ des cases fermées,
    les titres et la flèche de tri restent où ils étaient ; les filets des mémos gardent leur départ. Ordi inchangé."""
    pos = """() => { const r = e => e ? Math.round(e.getBoundingClientRect().left * 10) / 10 : null;
        const l = [...document.querySelectorAll('.categories > .category:not(.courses):not(.chat-card):not(.duel-card)')].find(c => c.querySelector('ul.items > .item input'));
        const f = document.querySelector('.categories > .category.collapsed:not(.courses):not(.has-people) .cat-quick');
        const m = document.querySelector('.category.courses:not(.collapsed)');
        return { dx: parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--ph-dx')) || 0,
          chk: r(l.querySelector('ul.items > .item input')), title: r(l.querySelector('.cat-title-group')), card: r(l),
          ul: getComputedStyle(l.querySelector('ul.items')).marginLeft, field: r(f),
          chkC: (b => b.left + b.width / 2)(l.querySelector('ul.items > .item input').getBoundingClientRect()),
          ordC: (b => b.left + b.width / 2)(l.querySelector(':scope > .cat-order svg').getBoundingClientRect()),
          dotC: m && (b => b.left + b.width / 2)(m.querySelector('.strike-dot').getBoundingClientRect()),
          mordC: m && (b => b.left + b.width / 2)(m.querySelector(':scope > .cat-order svg').getBoundingClientRect()),
          bulC: (e => e && (b => b.left + b.width / 2)(e.getBoundingClientRect()))(document.querySelector('.urgent-list .urgent-bullet')),
          txtL: l.querySelector('ul.items > .item .item-text').getBoundingClientRect().left,
          mtxtL: m && m.querySelector('.courses-item .item-text').getBoundingClientRect().left,
          trashL: document.getElementById('trashLink').getBoundingClientRect().left,
          memoLi: m && r(m.querySelector('.courses-item')), memoUl: m && r(m.querySelector('ul.items')), memoHandle: m && r(m.querySelector('.courses-item .drag-handle')) }; }"""
    async def prepare(page):
        await js(page, """() => { addCategory('Maison'); const a = DATA[DATA.length - 1]; addQuickTask(a, 'Trier la cave'); addQuickTask(a, 'Ampoule');
            addCategory('Bureau'); const b = DATA[DATA.length - 1]; addQuickTask(b, 'Agrafes');
            addCategory('Épicerie'); const m = DATA[DATA.length - 1]; setCoursesList(m.id, true); renderAll(); addCoursesQuick(m, 'Pain\\nLait'); renderAll();
            setFolded(b.id, true); unfoldCat(a.id); unfoldCat(m.id); renderAll(); }""")
        await page.evaluate("() => { window.dispatchEvent(new Event('resize')); }"); await page.wait_for_timeout(900)
    await prepare(pg)
    o = await js(pg, pos)
    check(o["dx"] == 0 and o["ul"] == "0px", f"ordi : décalage appliqué ({o})")
    check(o["bulC"] is None or abs(o["bulC"] - o["chkC"]) < 0.6, f"ordi : points de l'urgent hors de la colonne des cases ({o})")
    ctx, tel, errs = await _tel(pg)
    try:
        await prepare(tel)
        t = await js(tel, pos)
        check(t["dx"] == 20, f"téléphone : --ph-dx vaut {t['dx']}")
        check(abs(t["field"] - t["dx"] - t["chk"]) < 1.5, f"téléphone : le champ fermé a bougé ou les cases n'ont pas glissé ({t})")
        check(t["memoLi"] is not None and abs(t["memoLi"] - t["memoUl"] - t["dx"]) < 1.5, f"mémo : le filet part du bord ({t})")
        check(t["memoHandle"] is not None and t["memoHandle"] < t["memoLi"], f"mémo : la poignée n'a pas glissé ({t})")
        check(abs(t["ordC"] - t["txtL"]) < 0.6 and abs(t["mordC"] - t["mtxtL"]) < 0.6, f"flèche de tri pas centrée sur le début du texte ({t})")
        check(abs(t["trashL"] - t["chk"]) < 0.6, f"Corbeille pas sur le bord des cases ({t})")
        # 11.26 : sur iPhone, la poignée ⋮⋮ est plus large ou plus étroite (police de secours) : la flèche suit
        await tel.add_style_tag(content=".drag-handle{ letter-spacing:3px !important; }")
        await tel.evaluate("() => window.dispatchEvent(new Event('resize'))"); await tel.wait_for_timeout(600)
        t2 = await js(tel, pos)
        check(abs(t2["chkC"] - t["chkC"]) > 2, f"la poignée élargie n'a pas déplacé les cases ({t2})")
        check(abs(t2["ordC"] - t2["txtL"]) < 0.6 and abs(t2["mordC"] - t2["mtxtL"]) < 0.6, f"poignée d'une autre largeur : flèche de tri décentrée ({t2})")
        check(abs(t2["trashL"] - t2["chk"]) < 0.6, f"poignée d'une autre largeur : Corbeille décalée ({t2})")
        check(abs(t2["field"] - t2["dx"] - t2["chk"]) < 1.5, f"poignée d'une autre largeur : le champ fermé n'est plus à sa place ({t2})")
        check(t["bulC"] is None or abs(t["bulC"] - t["chkC"]) < 0.6, f"téléphone : points de l'urgent hors de la colonne des cases ({t})")
        check(not errs, "erreur JavaScript au téléphone : " + "; ".join(errs[:3]))
    finally:
        await ctx.close()

async def t_signets_au_doigt(pg):
    """Au doigt : un toucher sur l'onglet ouvre les signets, un deuxième les ferme, un doigt qui glisse (défilement)
    ne les ouvre pas, toucher un signet referme la pile."""
    ctx, tel, errs = await _tel(pg)
    try:
        for t in ("Maison", "Bureau", "Jardin"):
            c = await new_list(tel, t); await add_tasks(tel, c, "Une tâche")
        await tel.wait_for_timeout(300)
        cdp = await ctx.new_cdp_session(tel)
        bb = await tel.locator(".sig-tab").bounding_box(); x, y = bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2
        ouvert = lambda: js(tel, "document.getElementById('signets').classList.contains('open')")
        await _doigt(cdp, "touchStart", x, y); await tel.wait_for_timeout(60); await _doigt(cdp, "touchEnd"); await tel.wait_for_timeout(500)
        check(await ouvert(), "un toucher n'ouvre pas les signets (ou le clic qui suit les referme)")
        check(await js(tel, "document.querySelectorAll('.sig-pile .sig').length") >= 3, "la pile est vide")
        await _doigt(cdp, "touchStart", x, y); await tel.wait_for_timeout(60); await _doigt(cdp, "touchEnd"); await tel.wait_for_timeout(500)
        check(not await ouvert(), "un deuxième toucher ne referme pas les signets")
        await _doigt(cdp, "touchStart", x, y)
        for k in range(1, 6):
            await _doigt(cdp, "touchMove", x, y + k * 8); await tel.wait_for_timeout(20)
        await _doigt(cdp, "touchEnd"); await tel.wait_for_timeout(500)
        check(not await ouvert(), "un doigt qui glisse sur l'onglet ouvre les signets")
        # un signet touché fait aller à sa case
        await _doigt(cdp, "touchStart", x, y); await tel.wait_for_timeout(60); await _doigt(cdp, "touchEnd"); await tel.wait_for_timeout(400)
        await tel.locator(".sig-pile .sig").nth(1).tap(); await tel.wait_for_timeout(500)
        check(not await ouvert(), "la pile reste ouverte après avoir touché un signet")
        check(not errs, "erreur JavaScript au téléphone : " + "; ".join(errs[:3]))
    finally:
        await ctx.close()

async def t_signets(pg):
    """11.23 : la pile des signets suit l'ordre des cases, distingue listes et mémos, et mène à la bonne case."""
    a = await new_list(pg, "Maison"); await add_tasks(pg, a, "Porte", "Volet")
    m = await new_list(pg, "Courses", memo=True)
    for i in range(6): await new_list(pg, f"Liste {i}")
    z = await new_list(pg, "Tout en bas"); await add_tasks(pg, z, "Une")
    shots = os.environ.get("CAPTURES")
    await pg.click(".sig-tab"); await pg.wait_for_timeout(300)
    if shots: await pg.screenshot(path=f"{shots}/ordi-pile.png")
    ids = await js(pg, "() => [...document.querySelectorAll('.sig')].map(b => b.dataset.id)")
    ordre = await js(pg, "() => [...document.querySelectorAll('#categories > [id^=cat-]')].map(n => n.id.slice(4))")
    check(ids == ordre, "les signets ne suivent pas l'ordre des cases")
    check(await js(pg, f"() => document.querySelector('.sig[data-id=\"{m}\"]').classList.contains('sig-memo')"), "le mémo n'a pas son signet de mémo")
    check(await js(pg, f"() => document.querySelector('.sig[data-id=\"{a}\"] .sig-count').textContent") == "2", "bulle fausse")
    await pg.click(f".sig[data-id='{z}']"); await pg.wait_for_timeout(1200)
    check(not await js(pg, "document.getElementById('signets').classList.contains('open')"), "la pile reste ouverte")
    top = await js(pg, f"document.getElementById('cat-{z}').getBoundingClientRect().top")
    check(-2 < top < 80, f"la case n'est pas en haut de l'écran ({top})")
    check(await js(pg, f"document.getElementById('cat-{z}').classList.contains('sig-flash')"), "la case n'est pas cernée")
    if shots: await pg.screenshot(path=f"{shots}/ordi-arrivee.png")
    # l'onglet reste visible en bas de page
    vis = await js(pg, "(() => { const r = document.querySelector('.sig-tab').getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight && r.right <= innerWidth; })()")
    check(vis, "l'onglet n'est plus à l'écran après le défilement")
    # clic ailleurs : se referme
    await pg.click(".sig-tab"); await pg.mouse.click(20, 400); await pg.wait_for_timeout(200)
    check(not await js(pg, "document.getElementById('signets').classList.contains('open')"), "un clic ailleurs ne referme pas la pile")
    # survol (ordi) : la pile s'ouvre, et se referme quand on la quitte
    await pg.mouse.move(5, 5); await pg.wait_for_timeout(300)
    t = await pg.locator(".sig-tab").bounding_box()
    await pg.mouse.move(t["x"] + 15, t["y"] + 15, steps=3); await pg.wait_for_timeout(400)
    check(await js(pg, "document.getElementById('signets').classList.contains('open')"), "le survol n'ouvre pas la pile")
    await pg.mouse.move(5, 300, steps=3); await pg.wait_for_timeout(600)
    check(not await js(pg, "document.getElementById('signets').classList.contains('open')"), "ouverte au survol, la pile ne se referme pas quand on la quitte")
    # ouverte d'un clic : on la quitte et on fait défiler, elle reste ; un clic ailleurs la ferme
    await pg.click(".sig-tab"); await pg.mouse.move(5, 300, steps=3); await pg.mouse.wheel(0, 400); await pg.wait_for_timeout(700)
    check(await js(pg, "document.getElementById('signets').classList.contains('open')"), "ouverte d'un clic, la pile se ferme en défilant")
    await pg.mouse.click(20, 400); await pg.wait_for_timeout(200)
    check(not await js(pg, "document.getElementById('signets').classList.contains('open')"), "un clic ailleurs ne ferme pas la pile ouverte d'un clic")
    await js(pg, "window.scrollTo(0, 0)")
    # case fermée : entrouverte par le signet, pas punaisée ; elle attend qu'on y passe, puis se referme en la quittant
    await js(pg, "() => { DATA.forEach(y => setFolded(y.id, true)); renderAll(); }"); await pg.wait_for_timeout(300)
    await pg.click(".sig-tab"); await pg.wait_for_timeout(300)
    await pg.click(f".sig[data-id='{a}']"); await pg.wait_for_timeout(900)
    peek = f"document.getElementById('cat-{a}').classList.contains('peek')"
    check(await js(pg, peek), "le signet n'entrouvre pas la case fermée")
    check(await js(pg, f"isFolded('{a}')"), "le signet a punaisé la case")
    await pg.mouse.move(1250, 850, steps=6); await pg.wait_for_timeout(700)
    check(await js(pg, peek), "la case se referme avant qu'on y passe")
    b = await pg.locator(f"#cat-{a}").bounding_box()
    await pg.mouse.move(b["x"] + b["width"] / 2, b["y"] + 20, steps=5); await pg.wait_for_timeout(500)
    await pg.mouse.move(1250, 850, steps=5); await pg.wait_for_timeout(900)
    check(not await js(pg, peek), "survolée puis quittée, la case reste entrouverte")
    # duel : le nom de l'adversaire (11.24) ; simulé : le mode hors ligne n'a ni partage ni duel partagé
    nom = await js(pg, f"""() => {{ const d = '{z}', oD = isDuelList, oP = listPeople, oN = personName;
        isDuelList = id => id === d; listPeople = id => id === d ? ['u1'] : []; personName = u => u === 'u1' ? 'Hiske' : '?';
        Signets.open(); const t = document.querySelector('.sig[data-id="' + d + '"] .sig-title').textContent;
        Signets.close(); isDuelList = oD; listPeople = oP; personName = oN; return t; }}""")
    check(nom == "Duel avec Hiske", f"signet du duel : {nom}")
    # téléphone
    ctx = await pg.context.browser.new_context(viewport={"width": 390, "height": 760}, has_touch=True, is_mobile=True, device_scale_factor=2)
    tel = await ctx.new_page()
    await tel.goto(pg.url); await tel.wait_for_timeout(1200)
    for i in range(10): c = await new_list(tel, f"Liste {i}", memo=(i == 2)); await add_tasks(tel, c, "Une", "Deux")
    r = await js(tel, "(() => { const r = document.querySelector('.sig-tab').getBoundingClientRect(); return [r.right, r.width, r.height, innerWidth]; })()")
    check(abs(r[0] - r[3]) < 1.5 and r[2] >= 44, f"onglet du téléphone mal placé {r}")
    top = await js(tel, "document.querySelector('.sig-tab').getBoundingClientRect().top")
    check(top < 40, f"au téléphone, l'onglet n'est pas en haut de l'écran en haut de page ({top})")
    gap = await js(tel, "(() => { const t = document.querySelector('.sig-tab').getBoundingClientRect(); return Math.min(...[...document.querySelectorAll('.cat-full svg')].map(f => f.getBoundingClientRect().right > 0 ? t.left - f.getBoundingClientRect().right : 99)); })()")
    check(gap >= 0, f"au téléphone, l'onglet recouvre la flèche pleine page ({gap})")
    if shots: await tel.screenshot(path=f"{shots}/tel-ferme.png")
    await tel.tap(".sig-tab"); await tel.wait_for_timeout(300)
    if shots: await tel.screenshot(path=f"{shots}/tel-pile.png")
    h = await js(tel, "Math.min(...[...document.querySelectorAll('.sig')].map(b => b.getBoundingClientRect().height))")
    check(h >= 44, "signets trop petits au doigt")
    sw = await js(tel, "document.documentElement.scrollWidth <= innerWidth")
    check(sw, "la pile fait déborder la page de côté")
    # faire défiler derrière au doigt (appui sans toucher franc) : la pile reste ; un toucher ailleurs la ferme
    await js(tel, "() => { document.querySelector('.progress-card').dispatchEvent(new PointerEvent('pointerdown', { bubbles:true, pointerType:'touch' })); window.scrollBy(0, 300); }")
    await tel.wait_for_timeout(300)
    check(await js(tel, "document.getElementById('signets').classList.contains('open')"), "au doigt, faire défiler ferme la pile")
    await tel.tap("footer"); await tel.wait_for_timeout(300)
    check(not await js(tel, "document.getElementById('signets').classList.contains('open')"), "au doigt, toucher ailleurs ne ferme pas la pile")
    await ctx.close()

async def t_echo_en_retard(pg):
    """11.58.1 : l'écho en retard d'un de nos envois ne fait pas réapparaître un article rayé ; les gestes de l'autre arrivent toujours."""
    faux = (ROOT / "tests" / "faux-firebase.js").read_text(encoding="utf8")
    ctx = await pg.context.browser.new_context(viewport={"width": 1300, "height": 900})
    async def rep(r): await r.fulfill(status=200, headers={"Access-Control-Allow-Origin": "*", "Content-Type": "application/javascript"}, body=faux)
    await ctx.route("**/firebasejs/**", rep)
    p2 = await ctx.new_page()
    p2.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    await p2.goto(pg.url); await p2.wait_for_timeout(1000)
    c = await new_list(p2, "Shopping", memo=True)
    await add_tasks(p2, c, "Pain", "Lait", "Oeufs", "Riz")
    await js(p2, "() => { localStorage.setItem(Store.ns + 'sync', JSON.stringify({ uid:'moi1', bases:{} })); Sync.start(); }"); await p2.wait_for_timeout(2500)
    await js(p2, "id => { Store.setListSharing(id, ['moi1', 'hiske'], { hiske:'Hiske' }); renderAll(); }", c); await p2.wait_for_timeout(1200)
    raye = "id => [1, 3].map(i => !!state[id + ':' + i])"
    # nos deux envois reviennent 1,5 s plus tard, l'un après l'autre
    await js(p2, "() => { __S.lag = 1500; }")
    await js(p2, "id => setStruck(id + ':1', true)", c); await p2.wait_for_timeout(900)
    await js(p2, "id => setStruck(id + ':3', true)", c)
    for k in range(40):
        await p2.wait_for_timeout(100)
        check(await js(p2, raye, c) == [True, True], f"un article rayé réapparaît ({(k + 1) * 100} ms après)")
    # l'autre personne dé-raye, puis ajoute : ça doit arriver
    await js(p2, """id => { __S.lag = 100; const p = Object.keys(__S.docs).find(k => /lists\\//.test(k) && __S.docs[k].id === id), d = JSON.parse(JSON.stringify(__S.docs[p]));
        d.items[3].done = false; d.items.push({ id:'thiske1', base:{ t:'Beurre' } }); __S.put(p, d); }""", c)
    await p2.wait_for_timeout(700)
    check(await js(p2, raye, c) == [True, False], "le geste de l'autre personne n'arrive plus")
    check(await js(p2, "id => getEffectiveItems(DATA.find(x => x.id === id)).some(b => b.t === 'Beurre')", c), "l'ajout de l'autre personne n'arrive plus")
    await ctx.close()

async def t_partage_supprime_appli_fermee(pg):
    """11.63 : un duel ou une liste supprimés par leur créateur pendant que l'appli était fermée disparaissent à l'ouverture."""
    faux = (ROOT / "tests" / "faux-firebase.js").read_text(encoding="utf8")
    for hors_ligne in (False, True):
        ctx = await pg.context.browser.new_context(viewport={"width": 1300, "height": 900})
        async def rep(r): await r.fulfill(status=200, headers={"Access-Control-Allow-Origin": "*", "Content-Type": "application/javascript"}, body=faux)
        await ctx.route("**/firebasejs/**", rep)
        p2 = await ctx.new_page()
        p2.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
        await p2.goto(pg.url); await p2.wait_for_timeout(1000)
        mienne = await new_list(p2, "A moi")
        await add_tasks(p2, mienne, "Pain")
        # état de l'appareil à la fermeture : deux duels et une liste d'un autre, déjà synchronisés ;
        # en ligne : « parti » n'est plus partagé avec moi, « efface » n'existe plus, « reste » est toujours là
        await js(p2, """hors => {
            const mk = (id, type) => Object.assign({ id, cloudId:'papa_' + id, title:id, rank:50, owner:'papa', members:['papa', 'moi1'], items:[{ id:'t' + id, base:{ t:'x' } }] }, type ? { type } : {});
            const L = [mk('parti', 'duel'), mk('efface', 'duel'), mk('reste')], lists = {}, bases = {};
            L.forEach(l => { lists[l.cloudId] = l; });
            Store.writeDocs({ lists });
            const now = Store.readDocs().lists;
            L.forEach(l => { bases['list:' + l.cloudId] = SyncMerge.canon(now[l.cloudId]); });
            localStorage.setItem(Store.ns + 'sync', JSON.stringify({ uid:'moi1', bases }));
            window.__S = { docs:{}, ls:[], lag:100, tx:150, log:[], horsLigne:hors };
            const col = /essai/.test(location.pathname) ? 'essai_lists/' : 'lists/';
            const c = x => JSON.parse(JSON.stringify(x));
            if(!hors) __S.docs[col + 'papa_reste'] = Object.assign(c(now.papa_reste), { updatedAt:1 });
            __S.docs[col + 'papa_parti'] = Object.assign(c(now.papa_parti), { members:['papa'], deleted:1, updatedAt:1 });
            storeChangedElsewhere(Store.ns + 'remote'); Sync.start();
        }""", hors_ligne)
        await p2.wait_for_timeout(2500)
        vues = await js(p2, "() => Object.keys(Store.readDocs().lists).filter(k => k.startsWith('papa_')).sort()")
        if hors_ligne: check(vues == ["papa_efface", "papa_parti", "papa_reste"], f"sans réseau, rien ne doit disparaître : {vues}")
        else:
            check(vues == ["papa_reste"], f"une liste supprimée par son créateur reste affichée : {vues}")
            check(await js(p2, "() => !document.getElementById('cat-papa_parti') && !document.querySelector('.duel-card')"), "le duel supprimé est encore à l'écran")
        check(await js(p2, "id => getEffectiveItems(DATA.find(x => x.id === id)).length", mienne) == 1, "ma liste a changé")
        await ctx.close()

async def t_duel_invite_supprime(pg):
    """11.63 : l'invité d'un duel peut le supprimer, pour les deux ; une liste partagée reste à son créateur."""
    faux = (ROOT / "tests" / "faux-firebase.js").read_text(encoding="utf8")
    ctx = await pg.context.browser.new_context(viewport={"width": 1300, "height": 900})
    async def rep(r): await r.fulfill(status=200, headers={"Access-Control-Allow-Origin": "*", "Content-Type": "application/javascript"}, body=faux)
    await ctx.route("**/firebasejs/**", rep)
    p2 = await ctx.new_page()
    p2.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    await p2.goto(pg.url); await p2.wait_for_timeout(1000)
    await js(p2, """() => {
        const col = /essai/.test(location.pathname) ? 'essai_lists/' : 'lists/';
        const mk = (o, id, type) => Object.assign({ id, title:id, rank:50, owner:o, members:[o, o === 'moi1' ? 'lj' : 'moi1'], hasItems:true, items:[{ id:'t' + id, base:{ t:'nouvelle partie', duel:'partie', seed:11, g:380, vent:10, trou:22, decor:'pignons' } }], updatedAt:1 }, type ? { type } : {});
        window.__S = { docs:{ [col + 'papa_duel']:mk('papa', 'duel', 'duel'), [col + 'papa_liste']:mk('papa', 'liste') }, ls:[], lag:100, tx:150, log:[] };
        window.__col = col; localStorage.setItem(Store.ns + 'sync', JSON.stringify({ uid:'moi1', bases:{} })); Sync.start(); }""")
    await p2.wait_for_timeout(2500)
    check(await p2.locator(".duel-card").count() == 1, "le duel partagé n'est pas arrivé")
    check(await js(p2, "() => { const c = DATA.find(x => x.id === 'papa_liste'); return !deleteFullCategory(c.id) && !isCategoryDeleted(c.id); }"), "un invité peut supprimer une liste")
    await js(p2, "() => document.querySelector('.duel-card .chat-more').click()"); await p2.wait_for_timeout(200)
    b = "document.querySelector('.duel-card .chat-menu [data-a=del]')"
    check(await js(p2, f"!!{b}"), "pas de bouton pour supprimer le duel chez l'invité")
    await js(p2, f"{b}.click()")
    check("pour les deux" in await js(p2, f"{b}.textContent"), "l'avertissement ne dit pas que c'est pour les deux")
    await js(p2, f"{b}.click()"); await p2.wait_for_timeout(1500)
    check(await p2.locator(".duel-card").count() == 0, "le duel est encore à l'écran chez l'invité")
    d = await js(p2, "() => __S.docs[__col + 'papa_duel']")
    check(d and d.get("deleted") is not None, "la suppression n'est pas partie en ligne")
    check(d["members"] == ["papa", "moi1"] and d["owner"] == "papa" and len(d["items"]) == 1, "l'invité a changé autre chose que la suppression")
    check(await js(p2, "() => __S.docs[__col + 'papa_liste'].deleted === undefined"), "la liste partagée a été touchée")
    # chez le créateur, la fiche « supprimée » arrive : son duel disparaît aussi
    await js(p2, """() => { const m = JSON.parse(JSON.stringify(__S.docs[__col + 'papa_duel'])); Object.assign(m, { id:'mien', owner:'moi1', members:['moi1', 'lj'] }); delete m.deleted; m.items.forEach(i => delete i.edits); delete m.cloudId; __S.put(__col + 'moi1_mien', m); }""")
    await p2.wait_for_timeout(700)
    check(await p2.locator(".duel-card").count() == 1, "le duel du créateur n'est pas affiché")
    await js(p2, "() => { const m = JSON.parse(JSON.stringify(__S.docs[__col + 'moi1_mien'])); m.deleted = 0; __S.put(__col + 'moi1_mien', m); }")
    await p2.wait_for_timeout(700)
    check(await p2.locator(".duel-card").count() == 0, "le duel supprimé par l'invité reste chez son créateur")
    await ctx.close()

async def t_quitter_liste(pg):
    """11.63 : un invité quitte une liste ou un mémo : retiré chez lui, intact chez son créateur ; refusé en ligne : rien ne bouge."""
    faux = (ROOT / "tests" / "faux-firebase.js").read_text(encoding="utf8")
    ctx = await pg.context.browser.new_context(viewport={"width": 1300, "height": 900})
    async def rep(r): await r.fulfill(status=200, headers={"Access-Control-Allow-Origin": "*", "Content-Type": "application/javascript"}, body=faux)
    await ctx.route("**/firebasejs/**", rep)
    p2 = await ctx.new_page()
    p2.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    await p2.goto(pg.url); await p2.wait_for_timeout(1000)
    mienne = await new_list(p2, "A moi"); await add_tasks(p2, mienne, "Pain")
    await js(p2, """() => {
        const col = /essai/.test(location.pathname) ? 'essai_lists/' : 'lists/';
        const mk = (id, type) => Object.assign({ id, title:id, rank:50, owner:'papa', members:['papa', 'moi1', 'hiske'], hasItems:true, items:[{ id:'t' + id, base:{ t:'x' + id } }], updatedAt:1 }, type ? { type } : {});
        window.__S = { docs:{ [col + 'papa_liste']:mk('liste'), [col + 'papa_memo']:mk('memo', 'courses'), [col + 'papa_reste']:mk('reste') }, ls:[], lag:100, tx:150, log:[] };
        window.__col = col; localStorage.setItem(Store.ns + 'sync', JSON.stringify({ uid:'moi1', bases:{} })); Sync.start(); }""")
    await p2.wait_for_timeout(2500)
    async def ouvrir(c):
        await js(p2, "id => { editingCategoryTitle = id; catEditSnap = null; renderAll(); }", c); await p2.wait_for_timeout(300)
    b = lambda c: p2.locator(f"#cat-{c} .cat-leave")
    await ouvrir(mienne)
    check(await b(mienne).count() == 0 and await p2.locator(f"#cat-{mienne} .cat-remove").count() == 1, "« Quitter » proposé sur ma propre liste")
    await ouvrir("papa_liste")
    check(await p2.locator("#cat-papa_liste .cat-remove").count() == 1 and await b("papa_liste").count() == 1, "pas (seulement) « Quitter » chez l'invité")
    await js(p2, "() => { __S.refus = true; }")
    await b("papa_liste").click(); check("reste chez" in await b("papa_liste").inner_text(), "pas de confirmation")
    await b("papa_liste").click(); await p2.wait_for_timeout(700)
    check("toujours là" in await b("papa_liste").inner_text(), "un refus n'est pas dit")
    check(await js(p2, "() => !!Store.readDocs().lists.papa_liste"), "refusé en ligne, mais la liste a disparu")
    await js(p2, "() => { __S.refus = false; }")
    for c in ("papa_liste", "papa_memo"):
        await ouvrir(c)
        avant = await js(p2, "k => { const d = JSON.parse(JSON.stringify(__S.docs[k])); delete d.members; delete d.updatedAt; return d; }", (await js(p2, "__col")) + c)
        await b(c).click(); await b(c).click(); await p2.wait_for_timeout(1500)
        check(await p2.locator(f"#cat-{c}").count() == 0 and await js(p2, "id => !Store.readDocs().lists[id]", c), f"{c} est encore là")
        d = await js(p2, "k => __S.docs[k]", (await js(p2, "__col")) + c)
        check(d["members"] == ["papa", "hiske"], f"membres en ligne : {d['members']}")
        d.pop("members"); d.pop("updatedAt"); check(d == avant, "quitter a changé autre chose que les membres")
    check(await p2.locator("#cat-papa_reste").count() == 1 and await p2.locator(f"#cat-{mienne}").count() == 1, "une autre liste a disparu")
    await ctx.close()

async def t_liste_icone(pg):
    """11.64 : ?liste=… ouvre la liste en pleine page (id local, ou id en ligne arrivé par la synchro) ; icône à part ; sans elle, rien ne change."""
    check(await js(pg, "!!document.getElementById('manifestLink') && /faisan/.test(document.querySelector('link[rel=apple-touch-icon]').href)"), "l'icône de l'appli a changé")
    a = await new_list(pg, "Courses", memo=True); await new_list(pg, "Autre"); await add_tasks(pg, a, "Pain")
    await js(pg, "id => { editingCategoryTitle = id; catEditSnap = null; renderAll(); }", a)
    check(await pg.locator(f"#cat-{a} .cat-icone button:not(.cat-cacher)").count() == 1, "pas de lien dans la fenêtre de modification")
    lien = await js(pg, "id => listeIconeUrl(DATA.find(c => c.id === id))", a)
    check("liste=" + a in lien and "nom=Courses" in lien, f"lien : {lien}")
    q = "?" + lien.split("?")[1]
    await pg.goto(pg.url.split("?")[0] + q); await pg.wait_for_timeout(1000)
    check(await js(pg, "fullpageCat") == a and await pg.locator(f"#cat-{a}.fullpage").count() == 1, "la liste ne s'ouvre pas en pleine page")
    check(await js(pg, "!document.getElementById('manifestLink') && /courses/.test(document.querySelector('link[rel=apple-touch-icon]').href) && document.querySelector('meta[name=apple-mobile-web-app-title]').content === 'Courses' && /liste=/.test(location.search)"), "icône, nom ou adresse perdus")
    # 11.66 : aucune sortie vers le reste de l'appli
    await js(pg, "document.activeElement && document.activeElement.blur()"); await pg.keyboard.press("Escape"); await js(pg, "setFullpage(null)")
    check(await js(pg, "fullpageCat") == a and not await pg.locator(".fp-back").is_visible(), "on peut sortir de l'icône vers les autres listes")
    await js(pg, "id => { editingCategoryTitle = id; catEditSnap = null; renderAll(); }", a)
    check(await pg.locator(f"#cat-{a} .cat-icone").count() == 0, "« Cacher ici » proposé dans l'icône")
    # 11.66 : cachée parmi les listes, toujours là dans son icône, réaffichable, rien d'effacé
    await pg.goto(pg.url.split("?")[0]); await pg.wait_for_timeout(700)
    b = await js(pg, "DATA.find(c => c.title === 'Autre').id")
    await js(pg, "id => { editingCategoryTitle = id; catEditSnap = null; renderAll(); }", b)
    check(await pg.locator(".cat-cacher").count() == 0, "« Cacher ici » proposé sur une liste de tâches")
    await js(pg, "id => { editingCategoryTitle = id; catEditSnap = null; renderAll(); }", a)
    await pg.locator(f"#cat-{a} .cat-cacher").click(); await pg.wait_for_timeout(300)
    for _ in range(2):   # tout de suite, puis après avoir rouvert l'appli
        check(await pg.locator(f"#cat-{a}").count() == 0 and await pg.locator(f"#cat-{b}").count() == 1, "la liste n'est pas cachée (ou une autre l'est)")
        check("Courses" in await pg.locator("#cachees").inner_text(), "pas de moyen de la réafficher")
        check(await js(pg, "id => buildSnapshot().categories.some(c => c.id === id && c.items.length === 1)", a), "la liste cachée n'est plus sauvegardée")
        await pg.reload(); await pg.wait_for_timeout(700)
    base = pg.url
    await pg.goto(base + q); await pg.wait_for_timeout(900)
    check(await pg.locator(f"#cat-{a}.fullpage", has_text="Pain").count() == 1, "la liste cachée ne s'ouvre plus dans son icône")
    await pg.goto(base); await pg.wait_for_timeout(700); await pg.locator("#cachees button").click(); await pg.wait_for_timeout(300)
    check(await pg.locator(f"#cat-{a}", has_text="Pain").count() == 1 and not await pg.locator("#cachees").is_visible(), "la liste ne revient pas")
    # appareil vierge : rien, puis la liste arrive en ligne (chez l'invité, puis chez son créateur)
    faux = (ROOT / "tests" / "faux-firebase.js").read_text(encoding="utf8")
    for owner, local in (("papa", "papa_liste"), ("moi1", "liste")):
        ctx = await pg.context.browser.new_context(viewport={"width": 390, "height": 800})
        async def rep(r): await r.fulfill(status=200, headers={"Access-Control-Allow-Origin": "*", "Content-Type": "application/javascript"}, body=faux)
        await ctx.route("**/firebasejs/**", rep)
        p2 = await ctx.new_page(); errs = []; p2.on("pageerror", lambda e: errs.append(str(e)))
        await p2.goto(pg.url.split("?")[0] + f"?liste={owner}_liste&nom=Courses"); await p2.wait_for_timeout(800)
        check(await js(p2, "fullpageCat") is None, "pleine page sans liste")
        await js(p2, """owner => {
            const col = /essai/.test(location.pathname) ? 'essai_lists/' : 'lists/';
            window.__S = { docs:{ [col + owner + '_liste']:{ id:'liste', title:'Courses', type:'courses', rank:50, owner, members:['papa', 'moi1'], hasItems:true, items:[{ id:'t1', base:{ t:'Lait' } }], updatedAt:1 } }, ls:[], lag:100, tx:150, log:[] };
            localStorage.setItem(Store.ns + 'sync', JSON.stringify({ uid:'moi1', bases:{} })); Sync.start(); }""", owner)
        await p2.wait_for_timeout(2500)
        check(await js(p2, "fullpageCat") == local and await p2.locator(f"#cat-{local}.fullpage", has_text="Lait").count() == 1, f"liste de {owner} pas ouverte à l'arrivée de la synchro")
        check(await js(p2, "id => cloudIdOfList(id)", local) == owner + "_liste", "le lien n'est pas le même chez les deux")
        check(not errs, "erreur : " + "; ".join(errs[:2])); await ctx.close()
    # iPhone, dans Safari : les gestes d'installation, avec le nom de la liste
    ctx = await pg.context.browser.new_context(viewport={"width": 390, "height": 800}, user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1")
    p2 = await ctx.new_page(); await p2.goto(pg.url.split("?")[0] + "?liste=x&nom=Courses"); await p2.wait_for_timeout(800)
    check(await p2.locator(".ios-gate").count() == 1 and "Courses" in await p2.locator("#listeIcone").inner_text(), "pas la bonne fenêtre d'installation")
    if os.environ.get("CAPTURE"): await p2.screenshot(path=os.environ["CAPTURE"])
    await p2.locator("#listeIcone .ig-skip").click(); check(await p2.locator(".ios-gate").count() == 0, "« Continuer dans Safari » ne ferme pas")
    await ctx.close()

# --- lancement --------------------------------------------------------------
async def main():
    args = [a for a in sys.argv[1:] if a != "complet"]
    page = args[0] if args else "essai.html"
    url = (ROOT / page).as_uri()
    tests = [(n, f) for n, f in globals().items() if n.startswith("t_") and callable(f) and (not __import__("os").environ.get("SEUL") or __import__("os").environ["SEUL"] in n)]
    ok = 0
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=CHROME if os.path.exists(CHROME) else None, args=["--no-sandbox"])
        for name, fn in tests:
            ctx = await browser.new_context(viewport={"width": 1300, "height": 900})
            pg = await ctx.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            try:
                await pg.goto(url); await pg.wait_for_timeout(1200)
                await fn(pg)
                check(not errs, "erreur JavaScript : " + "; ".join(errs[:3]))
                print(f"  ok      {name[2:]}"); ok += 1
            except Exception as e:
                print(f"  ÉCHEC   {name[2:]} — {e}")
            await ctx.close()
        await browser.close()
    print(f"\n{ok}/{len(tests)} réussis sur {page}")
    tout = ok == len(tests)
    if "complet" in sys.argv[1:]:
        # chantier de la 11 : le banc doit se comporter exactement comme l'appli publiée
        import subprocess
        print("\ncomparateur jumeaux (index.html ↔ essai.html)…", flush=True)
        r = subprocess.run([sys.executable, str(ROOT / "tests" / "jumeaux.py")], env=dict(os.environ, COURT="1"))
        tout = tout and r.returncode == 0
    sys.exit(0 if tout else 1)

asyncio.run(main())
