# Résidence 512 — gestion de copropriété

Application Flask légère pour gérer les abonnements des 40 appartements, les dépenses communes et les soldes financiers. L’interface est en français et optimisée pour les téléphones comme pour les ordinateurs.

## Lancer l’application

Depuis le dossier du projet, ouvrez un terminal dans VS Code. Pour une première installation :

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Lancez ensuite `main.py` depuis VS Code (bouton Exécuter/Déboguer) ou depuis le terminal :

```powershell
.\.venv\Scripts\python.exe main.py
```

En local, l’application crée et conserve une clé de session aléatoire dans `.instance/session_key`. En déploiement, définissez `FLASK_SECRET_KEY` dans l’environnement. Le serveur local utilise le port `5056` : ouvrez <http://127.0.0.1:5056>. Laissez le terminal ouvert pendant l’utilisation.

Sur une nouvelle base, créez d’abord le compte administrateur principal :

```powershell
.\.venv\Scripts\python.exe create_admin.py
```

Le script demande le nom et le mot de passe sans afficher ce dernier à l’écran. Le mot de passe doit contenir au moins 12 caractères et est stocké sous forme de hachage. Il n’existe aucune page publique d’inscription. Pour réinitialiser le compte principal, utilisez `create_admin.py --reset-main`.

Si vous avez déjà créé le compte dans une ancienne version, ne relancez pas la création : connectez-vous avec les mêmes identifiants.
## Organisation du projet

```text
backend/
  auth/          connexion, déconnexion et identifiants du compte principal
  api/           routes JSON authentifiées
  services/      calculs financiers, validation et gestion des sauvegardes SQLite
  users.py       comptes secondaires et niveaux d’autorisation
  models.py      modèles métier typés (appartement, abonnement, dépense)
  database.py    schéma SQLite, connexions et données de structure
  routes.py      routes HTML et gestion des formulaires
frontend/
  templates/     vues Jinja en français
  static/        CSS, JavaScript et ressources visuelles
main.py          point d’entrée du serveur de développement
create_admin.py  création et réinitialisation terminale du compte principal
```

## Données et sécurité

- La base par défaut est `building.db`, à la racine du projet. Elle peut être déplacée avec la variable `BUILDING_DB`.
- La structure initialisée reprend le PDF : RDC et étages 1 à 9, quatre appartements par niveau, APP01 à APP40. Les enregistrements déjà présents dans `building.db` sont conservés.
- Les sommes sont enregistrées en centimes. Une contrainte SQLite empêche deux abonnements pour le même appartement, mois et année.
- Tous les montants sont affichés en dinars algériens (`DA`).
- Dans le tableau de bord, `Tous les mois` regroupe les paiements des douze mois de l’année sélectionnée ; chaque appartement réglé n’est compté qu’une fois dans l’indicateur de statut.
- Le solde est calculé ainsi : recettes des abonnements moins dépenses enregistrées pour la même année (ou toutes périodes dans le cumul général).
- Les actions de formulaire sont protégées par un jeton CSRF. Les pages de gestion et l’API nécessitent une session administrateur.
- Depuis l’icône d’administration en haut du tableau de bord, le compte principal peut télécharger une copie SQLite, remplacer la base active par un fichier validé (une sauvegarde de l’ancienne base est conservée à côté du fichier actif) et modifier le montant reporté de 2025, y compris le mettre à `0`.
- Les rôles sont contrôlés côté serveur : `read` (consultation), `write` (ajout et modification des abonnements et dépenses), `full` (gestion des abonnements, dépenses, appartements prédéfinis et autres comptes). Les nouveaux appartements ne peuvent pas être créés depuis l’application. Seul le compte principal peut modifier ses propres identifiants ; aucun rôle ne peut supprimer ou désactiver ce compte.
- Pour un accès hors de l’ordinateur local, utilisez HTTPS, définissez `COOKIE_SECURE=1`, protégez la clé de session et déployez derrière un serveur WSGI adapté. Le serveur intégré de Flask sert au développement local.

L’API de synthèse est disponible à `/api/tableau-de-bord?month=3&year=2026` une fois connecté. Les paramètres de filtre de l’interface sont `month` et `year`.
