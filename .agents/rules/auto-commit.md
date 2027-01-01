---
description: Commit chaque changement vérifié avec un commit conventionnel
trigger: always_on
---

# Commit automatique des changements

- Après chaque modification de code vérifiée (build/tests OK), créer immédiatement un commit git propre sans attendre la demande de l'utilisateur.
- Utiliser des messages de commit conventionnels (`feat(...)`, `fix(...)`, `style(...)`, `refactor(...)`, `docs(...)`, etc.) et des commits atomiques par changement logique.
- Dans le sandbox, si `.git` est en lecture seule, relancer la commande git avec `BypassSandbox: true`.
- Ne **jamais** exécuter `git push` ni déployer sans demande explicite de l'utilisateur.
