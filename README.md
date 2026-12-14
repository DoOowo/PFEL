# TP PFEL - Plateforme eLearning (M2 IAA, Octobre 2026)

## Lancer le projet
```
pip install streamlit pandas pytest
streamlit run app.py     # lancer l'application
pytest                   # lancer les tests
```
Compte admin : `admin@univ.dz`. Au premier lancement le mot de passe est lu dans la variable
d'environnement `ADMIN_PASSWORD`, sinon il est généré au hasard et affiché une seule fois dans la console.
(Supprimer `elearning.db` si elle date d'une ancienne version : le schéma a changé.)

## 1. Besoins
**Fonctionnels**
- Inscription / connexion avec 3 rôles (admin, enseignant, étudiant)
- Enseignant : créer des cours, ajouter des ressources, publier des devoirs, noter
- Étudiant : s'inscrire à un cours, consulter les ressources, rendre un devoir, voir son suivi
- Forum par cours (enseignant <-> étudiants)
- Admin : gérer les utilisateurs, voir les statistiques

**Non fonctionnels**
- Sécurité : mots de passe hachés (SHA-256), accès par rôle
- Simplicité d'utilisation, interface en français
- Intégrité des données (clés étrangères, contraintes UNIQUE)
- Portabilité (SQLite, aucun serveur à installer)

## 2. Acteurs et cas d'utilisation
```mermaid
flowchart LR
  E([Étudiant]) --- C1(S'inscrire à un cours)
  E --- C2(Consulter ressources)
  E --- C3(Rendre un devoir)
  E --- C4(Voir son suivi)
  P([Enseignant]) --- D1(Créer un cours)
  P --- D2(Ajouter ressources)
  P --- D3(Publier et noter devoirs)
  A([Admin]) --- A1(Gérer utilisateurs)
  A --- A2(Voir statistiques)
  E --- F(Utiliser le forum)
  P --- F
  E --- L(S'authentifier)
  P --- L
  A --- L
```

## 3. Diagramme de classes
```mermaid
classDiagram
  class User{ id nom email mdp role }
  class Cours{ id titre description }
  class Ressource{ id titre contenu }
  class Devoir{ id titre consigne }
  class Rendu{ id texte note commentaire }
  class Message{ id contenu date_envoi }
  User "1" --> "*" Cours : enseigne
  User "*" --> "*" Cours : est inscrit (Inscription)
  Cours "1" --> "*" Ressource
  Cours "1" --> "*" Devoir
  Devoir "1" --> "*" Rendu
  User "1" --> "*" Rendu : soumet
  Cours "1" --> "*" Message
  User "1" --> "*" Message : écrit
```

## 4. Modèle relationnel
- **users**(<u>id</u>, nom, email, mdp, role)
- **cours**(<u>id</u>, titre, description, #enseignant_id)
- **inscriptions**(<u>id</u>, #etudiant_id, #cours_id) - UNIQUE(etudiant_id, cours_id)
- **ressources**(<u>id</u>, #cours_id, titre, contenu)
- **devoirs**(<u>id</u>, #cours_id, titre, consigne)
- **rendus**(<u>id</u>, #devoir_id, #etudiant_id, texte, note, commentaire) - UNIQUE(devoir_id, etudiant_id)
- **messages**(<u>id</u>, #cours_id, #auteur_id, contenu, date_envoi)

## 5. Structure du code
- `database.py` : accès à la base et logique métier
- `app.py` : interface Streamlit (menu différent selon le rôle)
- `test_database.py` : tests automatiques (15 tests)

## 6. Sécurité
- Mots de passe : PBKDF2-SHA256 avec sel aléatoire (200 000 itérations)
- Politique : 8 caractères min, une lettre et un chiffre ; changement de mot de passe possible
- Blocage du compte 5 min après 5 échecs de connexion ; session expirée après 30 min d'inactivité
- Les comptes enseignants doivent être validés par l'admin
- Contrôles d'accès dans `database.py` (propriétaire du cours, inscription), pas seulement dans l'interface
- Requêtes SQL paramétrées ; contenus utilisateurs affichés en texte brut (`st.text`)
- Journal d'activité consultable par l'admin
- Messages génériques à l'inscription et à la connexion (pas d'énumération des comptes)

## 7. Limites / améliorations possibles
- Pas de dépôt de fichiers (les rendus sont du texte)
- Pas de HTTPS intégré : à placer derrière un reverse proxy TLS (nginx, Caddy)
- Pas de récupération de mot de passe par email, pas de double authentification
- Base SQLite non chiffrée : protéger le fichier (permissions, sauvegardes)
