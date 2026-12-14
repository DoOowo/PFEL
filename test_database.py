# test_database.py - tests des fonctionnalités et de la sécurité (lancer : pytest)
import pytest
import database as db

MDP = "motdepasse1"


@pytest.fixture(autouse=True)
def base_vide(tmp_path, monkeypatch):
    # chaque test utilise une base temporaire toute neuve
    monkeypatch.setenv("ADMIN_PASSWORD", "Admin2026pw")
    db.DB = str(tmp_path / "test.db")
    db.init_db()


def creer_cas():
    ens = db.creer_user("Prof", "prof@univ.dz", MDP, "enseignant")
    db.valider_enseignant(ens, 1)
    etu = db.creer_user("Ali", "ali@univ.dz", MDP, "etudiant")
    cours = db.ajouter_cours("Python", "Intro", ens)
    return ens, etu, cours


# ---------- fonctionnel ----------
def test_login_ok_et_ko():
    db.creer_user("Ali", "ali@univ.dz", MDP, "etudiant")
    user, err = db.login("ali@univ.dz", MDP)
    assert user["nom"] == "Ali" and err is None and "mdp" not in user
    assert db.login("ali@univ.dz", "faux")[1] == "identifiants"


def test_email_unique():
    db.creer_user("Ali", "ali@univ.dz", MDP, "etudiant")
    assert db.creer_user("Autre", "ali@univ.dz", "autremdp12", "etudiant") is None


def test_inscription_pas_de_doublon():
    ens, etu, cours = creer_cas()
    assert db.inscrire(etu, cours) is True
    assert db.inscrire(etu, cours) is False
    assert len(db.cours_etudiant(etu)) == 1


def test_rendu_et_note():
    ens, etu, cours = creer_cas()
    db.inscrire(etu, cours)
    dev = db.ajouter_devoir(cours, "TP1", "Fais le TP", ens)
    assert db.rendre_devoir(dev, etu, "ma réponse") is True
    rendu = db.rendus_du_devoir(dev)[0]
    assert db.noter(rendu["id"], 15, "bien", ens) is True
    assert db.noter(rendu["id"], 25, "trop", ens) is False  # note > 20 refusée
    assert db.suivi_etudiant(etu)[0]["moyenne"] == 15


def test_forum():
    ens, etu, cours = creer_cas()
    db.inscrire(etu, cours)
    assert db.poster_message(cours, etu, "   ") is False
    assert db.poster_message(cours, etu, "x" * 1001) is False
    assert db.poster_message(cours, etu, "Bonjour") is True
    assert len(db.messages(cours)) == 1


def test_suppression_user():
    ens, etu, cours = creer_cas()
    db.inscrire(etu, cours)
    assert db.supprimer_user(etu, 1) is True
    assert db.login("ali@univ.dz", MDP)[0] is None


# ---------- sécurité ----------
def test_hash_avec_sel():
    assert db.hash_mdp(MDP) != db.hash_mdp(MDP)           # sel différent à chaque fois
    assert db.verifier_mdp(MDP, db.hash_mdp(MDP))


def test_politique_mot_de_passe():
    assert db.creer_user("Ali", "a@univ.dz", "abc", "etudiant") is None
    assert db.creer_user("Ali", "a@univ.dz", "abcdefgh", "etudiant") is None  # pas de chiffre
    assert db.creer_user("Ali", "pas-un-email", MDP, "etudiant") is None


def test_admin_mdp_depuis_env():
    assert db.login("admin@univ.dz", "admin123")[0] is None   # plus de mot de passe par défaut
    assert db.login("admin@univ.dz", "Admin2026pw")[0]["role"] == "admin"


def test_enseignant_doit_etre_valide():
    ens = db.creer_user("Prof", "prof@univ.dz", MDP, "enseignant")
    assert db.login("prof@univ.dz", MDP)[1] == "attente"
    assert db.ajouter_cours("Cours", "", ens) is None
    db.valider_enseignant(ens, 1)
    assert db.login("prof@univ.dz", MDP)[0] is not None


def test_blocage_apres_5_echecs():
    db.creer_user("Ali", "ali@univ.dz", MDP, "etudiant")
    for _ in range(5):
        db.login("ali@univ.dz", "mauvais1")
    assert db.login("ali@univ.dz", MDP)[1] == "bloque"     # même avec le bon mot de passe


def test_autre_prof_ne_peut_pas_noter():
    ens, etu, cours = creer_cas()
    ens2 = db.creer_user("Prof2", "prof2@univ.dz", MDP, "enseignant")
    db.valider_enseignant(ens2, 1)
    db.inscrire(etu, cours)
    dev = db.ajouter_devoir(cours, "TP1", "...", ens)
    db.rendre_devoir(dev, etu, "réponse")
    rendu = db.rendus_du_devoir(dev)[0]
    assert db.noter(rendu["id"], 10, "", ens2) is False
    assert db.ajouter_ressource(cours, "Intrus", "...", ens2) is False


def test_non_inscrit_ne_peut_pas_rendre_ni_poster():
    ens, etu, cours = creer_cas()
    dev = db.ajouter_devoir(cours, "TP1", "...", ens)
    assert db.rendre_devoir(dev, etu, "réponse") is False
    assert db.poster_message(cours, etu, "coucou") is False


def test_suppression_prof_avec_cours_refusee():
    ens, etu, cours = creer_cas()
    assert db.supprimer_user(ens, 1) is False


def test_changement_mdp_et_journal():
    uid = db.creer_user("Ali", "ali@univ.dz", MDP, "etudiant")
    assert db.changer_mdp(uid, "faux", "nouveau123") is False
    assert db.changer_mdp(uid, MDP, "nouveau123") is True
    assert db.login("ali@univ.dz", "nouveau123")[0] is not None
    actions = [j["action"] for j in db.journal()]
    assert "changement de mot de passe" in actions
