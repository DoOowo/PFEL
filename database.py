# database.py - base de données (SQLite), logique métier et sécurité
import sqlite3
import hashlib
import hmac
import os
import re
import secrets
import time

DB = "elearning.db"
MAX_ECHECS = 5         # tentatives de connexion avant blocage
DUREE_BLOCAGE = 300    # blocage de 5 minutes (en secondes)


# ---------- sécurité ----------
def hash_mdp(mdp, sel=None):
    # PBKDF2 avec un sel aléatoire, stocké sous la forme "sel:hash"
    sel = sel or os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", mdp.encode(), sel, 200_000)
    return sel.hex() + ":" + h.hex()


def verifier_mdp(mdp, stocke):
    sel = bytes.fromhex(stocke.split(":")[0])
    return hmac.compare_digest(hash_mdp(mdp, sel), stocke)


def mdp_valide(mdp):
    # 8 caractères minimum, au moins une lettre et un chiffre
    return len(mdp) >= 8 and bool(re.search("[A-Za-z]", mdp)) and bool(re.search("[0-9]", mdp))


def email_valide(email):
    return re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) is not None


def run(sql, params=(), ecrire=False):
    """Execute une requete et renvoie les lignes (ou l'id inséré si ecrire=True)"""
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    cur = con.execute(sql, params)
    if ecrire:
        con.commit()
        res = cur.lastrowid
    else:
        res = cur.fetchall()
    con.close()
    return res


def init_db():
    run("""CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nom TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        mdp TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('admin','enseignant','etudiant')),
        valide INTEGER NOT NULL DEFAULT 1,
        echecs INTEGER NOT NULL DEFAULT 0,
        bloque_jusqua REAL NOT NULL DEFAULT 0)""", ecrire=True)
    run("""CREATE TABLE IF NOT EXISTS cours(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        titre TEXT NOT NULL,
        description TEXT,
        enseignant_id INTEGER NOT NULL REFERENCES users(id))""", ecrire=True)
    run("""CREATE TABLE IF NOT EXISTS inscriptions(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        etudiant_id INTEGER NOT NULL REFERENCES users(id),
        cours_id INTEGER NOT NULL REFERENCES cours(id),
        UNIQUE(etudiant_id, cours_id))""", ecrire=True)
    run("""CREATE TABLE IF NOT EXISTS ressources(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cours_id INTEGER NOT NULL REFERENCES cours(id),
        titre TEXT NOT NULL,
        contenu TEXT)""", ecrire=True)
    run("""CREATE TABLE IF NOT EXISTS devoirs(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cours_id INTEGER NOT NULL REFERENCES cours(id),
        titre TEXT NOT NULL,
        consigne TEXT)""", ecrire=True)
    run("""CREATE TABLE IF NOT EXISTS rendus(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        devoir_id INTEGER NOT NULL REFERENCES devoirs(id),
        etudiant_id INTEGER NOT NULL REFERENCES users(id),
        texte TEXT,
        note REAL,
        commentaire TEXT,
        UNIQUE(devoir_id, etudiant_id))""", ecrire=True)
    run("""CREATE TABLE IF NOT EXISTS messages(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cours_id INTEGER NOT NULL REFERENCES cours(id),
        auteur_id INTEGER NOT NULL REFERENCES users(id),
        contenu TEXT NOT NULL,
        date_envoi TEXT DEFAULT CURRENT_TIMESTAMP)""", ecrire=True)
    # journal d'activité (pas de clé étrangère : on garde la trace même si l'user est supprimé)
    run("""CREATE TABLE IF NOT EXISTS journal(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        action TEXT NOT NULL,
        date_action TEXT DEFAULT CURRENT_TIMESTAMP)""", ecrire=True)
    # compte admin : mot de passe pris dans ADMIN_PASSWORD ou généré au hasard
    if not run("SELECT id FROM users WHERE role='admin'"):
        mdp = os.environ.get("ADMIN_PASSWORD") or secrets.token_urlsafe(9)
        creer_user("Administrateur", "admin@univ.dz", mdp, "admin", verif=False)
        print(f"[INIT] compte admin : admin@univ.dz / {mdp}  (affiché une seule fois, à noter)")


def journaliser(user_id, action):
    run("INSERT INTO journal(user_id, action) VALUES(?,?)", (user_id, action), ecrire=True)


def journal():
    return run("""SELECT j.date_action, u.nom, j.action FROM journal j
                  LEFT JOIN users u ON u.id=j.user_id ORDER BY j.id DESC LIMIT 100""")


# ---------- utilisateurs ----------
def creer_user(nom, email, mdp, role, verif=True):
    """Renvoie l'id, ou None si les infos sont invalides ou si l'email existe déjà
    (même réponse dans les deux cas pour ne pas révéler quels emails existent)"""
    if verif and (not mdp_valide(mdp) or not email_valide(email)
                  or nom.strip() == "" or len(nom) > 100):
        return None
    valide = 0 if role == "enseignant" else 1   # un enseignant doit être validé par l'admin
    try:
        uid = run("INSERT INTO users(nom,email,mdp,role,valide) VALUES(?,?,?,?,?)",
                  (nom.strip(), email, hash_mdp(mdp), role, valide), ecrire=True)
    except sqlite3.IntegrityError:
        return None
    journaliser(uid, "création de compte (" + role + ")")
    return uid


def login(email, mdp):
    """Renvoie (user, erreur). erreur : None, 'identifiants', 'bloque' ou 'attente'"""
    res = run("SELECT * FROM users WHERE email=?", (email,))
    if not res:
        hash_mdp(mdp)  # même temps de calcul qu'un vrai essai
        return None, "identifiants"
    u = dict(res[0])
    if u["bloque_jusqua"] > time.time():
        return None, "bloque"
    if not verifier_mdp(mdp, u["mdp"]):
        echecs = u["echecs"] + 1
        blocage = 0
        if echecs >= MAX_ECHECS:
            blocage, echecs = time.time() + DUREE_BLOCAGE, 0
        run("UPDATE users SET echecs=?, bloque_jusqua=? WHERE id=?",
            (echecs, blocage, u["id"]), ecrire=True)
        journaliser(u["id"], "échec de connexion")
        return None, "identifiants"
    if not u["valide"]:
        return None, "attente"
    run("UPDATE users SET echecs=0 WHERE id=?", (u["id"],), ecrire=True)
    journaliser(u["id"], "connexion")
    u.pop("mdp")  # on ne garde pas le hash en mémoire de session
    return u, None


def changer_mdp(user_id, ancien, nouveau):
    res = run("SELECT mdp FROM users WHERE id=?", (user_id,))
    if not res or not verifier_mdp(ancien, res[0]["mdp"]) or not mdp_valide(nouveau):
        return False
    run("UPDATE users SET mdp=? WHERE id=?", (hash_mdp(nouveau), user_id), ecrire=True)
    journaliser(user_id, "changement de mot de passe")
    return True


def liste_users():
    return run("SELECT id, nom, email, role, valide FROM users ORDER BY role, nom")


def enseignants_en_attente():
    return run("SELECT id, nom, email FROM users WHERE role='enseignant' AND valide=0")


def valider_enseignant(user_id, admin_id):
    run("UPDATE users SET valide=1 WHERE id=? AND role='enseignant'", (user_id,), ecrire=True)
    journaliser(admin_id, f"validation de l'enseignant {user_id}")


def supprimer_user(user_id, admin_id=None):
    # un enseignant qui a encore des cours ne peut pas être supprimé
    if run("SELECT id FROM cours WHERE enseignant_id=?", (user_id,)):
        return False
    run("DELETE FROM messages WHERE auteur_id=?", (user_id,), ecrire=True)
    run("DELETE FROM rendus WHERE etudiant_id=?", (user_id,), ecrire=True)
    run("DELETE FROM inscriptions WHERE etudiant_id=?", (user_id,), ecrire=True)
    run("DELETE FROM users WHERE id=? AND role!='admin'", (user_id,), ecrire=True)
    journaliser(admin_id, f"suppression de l'utilisateur {user_id}")
    return True


# ---------- vérifications d'accès (côté base, pas seulement dans l'interface) ----------
def est_proprietaire(cours_id, ens_id):
    return bool(run("SELECT id FROM cours WHERE id=? AND enseignant_id=?", (cours_id, ens_id)))


def est_inscrit(cours_id, etu_id):
    return bool(run("SELECT id FROM inscriptions WHERE cours_id=? AND etudiant_id=?",
                    (cours_id, etu_id)))


# ---------- cours ----------
def ajouter_cours(titre, description, ens_id):
    ok = run("SELECT id FROM users WHERE id=? AND role='enseignant' AND valide=1", (ens_id,))
    if not ok or titre.strip() == "" or len(titre) > 100 or len(description) > 2000:
        return None
    return run("INSERT INTO cours(titre,description,enseignant_id) VALUES(?,?,?)",
               (titre.strip(), description, ens_id), ecrire=True)


def tous_les_cours():
    return run("""SELECT c.*, u.nom AS enseignant FROM cours c
                  JOIN users u ON u.id=c.enseignant_id""")


def cours_enseignant(ens_id):
    return run("SELECT * FROM cours WHERE enseignant_id=?", (ens_id,))


def cours_etudiant(etu_id):
    return run("""SELECT c.* FROM cours c JOIN inscriptions i ON i.cours_id=c.id
                  WHERE i.etudiant_id=?""", (etu_id,))


def inscrire(etu_id, cours_id):
    try:
        run("INSERT INTO inscriptions(etudiant_id,cours_id) VALUES(?,?)",
            (etu_id, cours_id), ecrire=True)
        return True
    except sqlite3.IntegrityError:
        return False  # déjà inscrit


def etudiants_du_cours(cours_id):
    return run("""SELECT u.id, u.nom, u.email FROM users u
                  JOIN inscriptions i ON i.etudiant_id=u.id WHERE i.cours_id=?""", (cours_id,))


# ---------- ressources / devoirs ----------
def ajouter_ressource(cours_id, titre, contenu, ens_id):
    if not est_proprietaire(cours_id, ens_id) or titre.strip() == "" \
            or len(titre) > 100 or len(contenu) > 5000:
        return False
    run("INSERT INTO ressources(cours_id,titre,contenu) VALUES(?,?,?)",
        (cours_id, titre, contenu), ecrire=True)
    return True


def ressources(cours_id):
    return run("SELECT * FROM ressources WHERE cours_id=?", (cours_id,))


def ajouter_devoir(cours_id, titre, consigne, ens_id):
    if not est_proprietaire(cours_id, ens_id) or titre.strip() == "" \
            or len(titre) > 100 or len(consigne) > 5000:
        return None
    return run("INSERT INTO devoirs(cours_id,titre,consigne) VALUES(?,?,?)",
               (cours_id, titre, consigne), ecrire=True)


def devoirs(cours_id):
    return run("SELECT * FROM devoirs WHERE cours_id=?", (cours_id,))


def rendre_devoir(devoir_id, etu_id, texte):
    d = run("SELECT cours_id FROM devoirs WHERE id=?", (devoir_id,))
    if not d or not est_inscrit(d[0]["cours_id"], etu_id) or len(texte) > 5000:
        return False
    # si l'étudiant a déjà rendu, on remplace le texte
    if run("SELECT id FROM rendus WHERE devoir_id=? AND etudiant_id=?", (devoir_id, etu_id)):
        run("UPDATE rendus SET texte=? WHERE devoir_id=? AND etudiant_id=?",
            (texte, devoir_id, etu_id), ecrire=True)
    else:
        run("INSERT INTO rendus(devoir_id,etudiant_id,texte) VALUES(?,?,?)",
            (devoir_id, etu_id, texte), ecrire=True)
    return True


def rendus_du_devoir(devoir_id):
    return run("""SELECT r.*, u.nom FROM rendus r JOIN users u ON u.id=r.etudiant_id
                  WHERE r.devoir_id=?""", (devoir_id,))


def noter(rendu_id, note, commentaire, ens_id):
    # seul l'enseignant du cours peut noter, et la note doit être entre 0 et 20
    r = run("""SELECT d.cours_id FROM rendus r JOIN devoirs d ON d.id=r.devoir_id
               WHERE r.id=?""", (rendu_id,))
    if not r or not est_proprietaire(r[0]["cours_id"], ens_id):
        return False
    if note < 0 or note > 20 or len(commentaire) > 500:
        return False
    run("UPDATE rendus SET note=?, commentaire=? WHERE id=?",
        (note, commentaire, rendu_id), ecrire=True)
    journaliser(ens_id, f"note attribuée (rendu {rendu_id})")
    return True


# ---------- messages (forum) ----------
def poster_message(cours_id, auteur_id, contenu):
    # il faut être le prof du cours ou un étudiant inscrit
    if not (est_proprietaire(cours_id, auteur_id) or est_inscrit(cours_id, auteur_id)):
        return False
    if contenu.strip() == "" or len(contenu) > 1000:
        return False
    run("INSERT INTO messages(cours_id,auteur_id,contenu) VALUES(?,?,?)",
        (cours_id, auteur_id, contenu), ecrire=True)
    return True


def messages(cours_id):
    return run("""SELECT m.contenu, m.date_envoi, u.nom, u.role FROM messages m
                  JOIN users u ON u.id=m.auteur_id WHERE m.cours_id=?
                  ORDER BY m.id DESC""", (cours_id,))


# ---------- suivi des apprentissages ----------
def suivi_etudiant(etu_id):
    """Pour chaque cours : nb de devoirs, nb rendus, moyenne"""
    resultat = []
    for c in cours_etudiant(etu_id):
        nb_dev = len(devoirs(c["id"]))
        rendus = run("""SELECT r.note FROM rendus r JOIN devoirs d ON d.id=r.devoir_id
                        WHERE d.cours_id=? AND r.etudiant_id=?""", (c["id"], etu_id))
        notes = [r["note"] for r in rendus if r["note"] is not None]
        moyenne = round(sum(notes) / len(notes), 2) if notes else None
        resultat.append({"cours": c["titre"], "devoirs": nb_dev,
                         "rendus": len(rendus), "moyenne": moyenne})
    return resultat


def stats_globales():
    return {
        "etudiants": run("SELECT COUNT(*) n FROM users WHERE role='etudiant'")[0]["n"],
        "enseignants": run("SELECT COUNT(*) n FROM users WHERE role='enseignant'")[0]["n"],
        "cours": run("SELECT COUNT(*) n FROM cours")[0]["n"],
    }
