# app.py - interface web (Streamlit)
# lancer avec : streamlit run app.py
import time
import streamlit as st
import pandas as pd
import database as db

st.set_page_config(page_title="Plateforme eLearning")
db.init_db()

# l'utilisateur connecté est gardé dans session_state
if "user" not in st.session_state:
    st.session_state.user = None


# ------------------------------------------------------------------
# Page de connexion / inscription
# ------------------------------------------------------------------
def page_connexion():
    st.title("Plateforme eLearning")
    onglet1, onglet2 = st.tabs(["Connexion", "Créer un compte"])

    with onglet1:
        email = st.text_input("Email", key="l_email")
        mdp = st.text_input("Mot de passe", type="password", key="l_mdp")
        if st.button("Se connecter"):
            user, err = db.login(email, mdp)
            if user:
                st.session_state.user = user
                st.session_state.derniere_activite = time.time()
                st.rerun()
            elif err == "bloque":
                st.error("Trop de tentatives : compte bloqué 5 minutes")
            elif err == "attente":
                st.warning("Ton compte enseignant attend la validation de l'administrateur")
            else:
                st.error("Email ou mot de passe incorrect")

    with onglet2:
        nom = st.text_input("Nom complet")
        email2 = st.text_input("Email", key="r_email")
        mdp2 = st.text_input("Mot de passe", type="password", key="r_mdp")
        role = st.selectbox("Je suis", ["etudiant", "enseignant"])
        if st.button("S'inscrire"):
            if db.creer_user(nom, email2, mdp2, role) is None:
                st.error("Inscription impossible : vérifie les champs (email valide, "
                         "mot de passe de 8 caractères min avec une lettre et un chiffre)")
            elif role == "enseignant":
                st.success("Demande envoyée : l'administrateur doit valider ton compte")
            else:
                st.success("Compte créé, tu peux te connecter !")


# ------------------------------------------------------------------
# Espace ADMIN
# ------------------------------------------------------------------
def page_admin(menu):
    if menu == "Statistiques":
        st.header("Statistiques")
        s = db.stats_globales()
        c1, c2, c3 = st.columns(3)
        c1.metric("Étudiants", s["etudiants"])
        c2.metric("Enseignants", s["enseignants"])
        c3.metric("Cours", s["cours"])

    elif menu == "Utilisateurs":
        st.header("Gestion des utilisateurs")
        users = db.liste_users()
        st.dataframe(pd.DataFrame([dict(u) for u in users]))
        choix = {f"{u['nom']} ({u['role']})": u["id"] for u in users if u["role"] != "admin"}
        if choix:
            qui = st.selectbox("Supprimer un utilisateur", list(choix.keys()))
            if st.button("Supprimer"):
                if db.supprimer_user(choix[qui], st.session_state.user["id"]):
                    st.rerun()
                else:
                    st.error("Impossible : cet enseignant a encore des cours")

    elif menu == "Cours":
        st.header("Tous les cours")
        cours = db.tous_les_cours()
        if cours:
            st.dataframe(pd.DataFrame([dict(c) for c in cours]))
        else:
            st.info("Aucun cours pour le moment")

    elif menu == "Validations":
        st.header("Enseignants en attente de validation")
        attente = db.enseignants_en_attente()
        if not attente:
            st.info("Aucune demande")
        for e in attente:
            st.text(f"{e['nom']} - {e['email']}")
            if st.button("Valider", key=f"v{e['id']}"):
                db.valider_enseignant(e["id"], st.session_state.user["id"])
                st.rerun()

    elif menu == "Journal":
        st.header("Journal d'activité")
        st.dataframe(pd.DataFrame([dict(j) for j in db.journal()]))


# ------------------------------------------------------------------
# Espace ENSEIGNANT
# ------------------------------------------------------------------
def choisir_cours(liste):
    """petit selectbox pour choisir un cours, renvoie son id"""
    if not liste:
        st.info("Aucun cours disponible")
        return None
    noms = {c["titre"]: c["id"] for c in liste}
    return noms[st.selectbox("Cours", list(noms.keys()))]


def page_enseignant(menu):
    user = st.session_state.user

    if menu == "Mes cours":
        st.header("Mes cours")
        with st.form("nouveau_cours", clear_on_submit=True):
            titre = st.text_input("Titre du cours")
            desc = st.text_area("Description")
            if st.form_submit_button("Créer le cours") and titre:
                db.ajouter_cours(titre, desc, user["id"])
                st.success("Cours créé")
        for c in db.cours_enseignant(user["id"]):
            nb = len(db.etudiants_du_cours(c["id"]))
            st.write(f"**{c['titre']}** - {c['description']} ({nb} étudiant(s))")

    elif menu == "Ressources":
        st.header("Ressources pédagogiques")
        cid = choisir_cours(db.cours_enseignant(user["id"]))
        if cid:
            with st.form("res", clear_on_submit=True):
                titre = st.text_input("Titre")
                contenu = st.text_area("Contenu / lien")
                if st.form_submit_button("Ajouter") and titre:
                    db.ajouter_ressource(cid, titre, contenu, user["id"])
            for r in db.ressources(cid):
                with st.expander(r["titre"]):
                    st.text(r["contenu"])

    elif menu == "Devoirs et notes":
        st.header("Devoirs et notes")
        cid = choisir_cours(db.cours_enseignant(user["id"]))
        if cid:
            with st.form("dev", clear_on_submit=True):
                titre = st.text_input("Titre du devoir")
                consigne = st.text_area("Consigne")
                if st.form_submit_button("Publier") and titre:
                    db.ajouter_devoir(cid, titre, consigne, user["id"])
            for d in db.devoirs(cid):
                st.subheader(d["titre"])
                rendus = db.rendus_du_devoir(d["id"])
                if not rendus:
                    st.caption("Aucun rendu")
                for r in rendus:
                    with st.expander(f"{r['nom']} - note : {r['note']}"):
                        st.text(r["texte"])
                        note = st.number_input("Note /20", 0.0, 20.0, float(r["note"] or 0),
                                               key=f"n{r['id']}")
                        com = st.text_input("Commentaire", r["commentaire"] or "",
                                            key=f"c{r['id']}")
                        if st.button("Enregistrer", key=f"b{r['id']}"):
                            db.noter(r["id"], note, com, user["id"])
                            st.rerun()

    elif menu == "Forum":
        page_forum(db.cours_enseignant(user["id"]))


# ------------------------------------------------------------------
# Espace ETUDIANT
# ------------------------------------------------------------------
def page_etudiant(menu):
    user = st.session_state.user

    if menu == "Catalogue":
        st.header("Catalogue des cours")
        deja = [c["id"] for c in db.cours_etudiant(user["id"])]
        for c in db.tous_les_cours():
            st.write(f"**{c['titre']}** (Pr. {c['enseignant']}) - {c['description']}")
            if c["id"] in deja:
                st.caption("Déjà inscrit")
            elif st.button("S'inscrire", key=f"i{c['id']}"):
                db.inscrire(user["id"], c["id"])
                st.rerun()

    elif menu == "Mes cours":
        st.header("Mes cours")
        cid = choisir_cours(db.cours_etudiant(user["id"]))
        if cid:
            st.subheader("Ressources")
            for r in db.ressources(cid):
                with st.expander(r["titre"]):
                    st.text(r["contenu"])
            st.subheader("Devoirs")
            for d in db.devoirs(cid):
                st.markdown(f"**{d['titre']}** : {d['consigne']}")
                texte = st.text_area("Ta réponse", key=f"t{d['id']}")
                if st.button("Rendre", key=f"r{d['id']}"):
                    if db.rendre_devoir(d["id"], user["id"], texte):
                        st.success("Devoir envoyé")
                    else:
                        st.error("Envoi impossible (texte trop long ou cours non suivi)")

    elif menu == "Forum":
        page_forum(db.cours_etudiant(user["id"]))

    elif menu == "Mon suivi":
        st.header("Suivi de mes apprentissages")
        suivi = db.suivi_etudiant(user["id"])
        if suivi:
            df = pd.DataFrame(suivi)
            st.dataframe(df)
            st.bar_chart(df.set_index("cours")["moyenne"])
        else:
            st.info("Tu n'es inscrit à aucun cours")


# ------------------------------------------------------------------
# Forum (commun enseignant / étudiant)
# ------------------------------------------------------------------
def page_forum(liste_cours):
    st.header("Forum du cours")
    cid = choisir_cours(liste_cours)
    if cid:
        msg = st.text_area("Ton message")
        if st.button("Envoyer"):
            if db.poster_message(cid, st.session_state.user["id"], msg):
                st.rerun()
            else:
                st.warning("Message vide, trop long ou accès refusé")
        for m in db.messages(cid):
            # st.text : pas d'interprétation du markdown (évite liens/images piégés)
            st.text(f"{m['nom']} ({m['role']}) - {m['date_envoi']}")
            st.text(m["contenu"])
            st.divider()


# ------------------------------------------------------------------
# Programme principal : menu selon le rôle
# ------------------------------------------------------------------
def page_compte():
    st.header("Mon compte")
    ancien = st.text_input("Ancien mot de passe", type="password")
    nouveau = st.text_input("Nouveau mot de passe", type="password")
    if st.button("Changer le mot de passe"):
        if db.changer_mdp(st.session_state.user["id"], ancien, nouveau):
            st.success("Mot de passe modifié")
        else:
            st.error("Ancien mot de passe faux ou nouveau mot de passe trop faible")


MENUS = {
    "admin": ["Statistiques", "Utilisateurs", "Cours", "Validations", "Journal", "Mon compte"],
    "enseignant": ["Mes cours", "Ressources", "Devoirs et notes", "Forum", "Mon compte"],
    "etudiant": ["Catalogue", "Mes cours", "Forum", "Mon suivi", "Mon compte"],
}

user = st.session_state.user
# déconnexion automatique après 30 minutes d'inactivité
if user and time.time() - st.session_state.get("derniere_activite", 0) > 1800:
    st.session_state.user = None
    user = None
    st.warning("Session expirée, reconnecte-toi")
if user is None:
    page_connexion()
else:
    st.session_state.derniere_activite = time.time()
    st.sidebar.write(f"👤 {user['nom']} ({user['role']})")
    menu = st.sidebar.radio("Menu", MENUS[user["role"]])
    if st.sidebar.button("Déconnexion"):
        st.session_state.user = None
        st.rerun()

    if menu == "Mon compte":
        page_compte()
    elif user["role"] == "admin":
        page_admin(menu)
    elif user["role"] == "enseignant":
        page_enseignant(menu)
    else:
        page_etudiant(menu)
