# Soirées Malte

Page de réservation des soirées Life Events Malta, à mettre en lien dans la bio Instagram.

- Les soirées sont lues automatiquement deux fois par jour sur la page publique de Life Events Ltd sur GetYourTickets, et chaque bouton « Réserver » garde le code affilié.
- Pour changer un texte, un prix « dès », le numéro WhatsApp ou l'Instagram : modifier `config.json`. La page se met à jour toute seule après l'enregistrement.
- Pour cacher une soirée : ajouter `"hide": true` sous son nom dans `config.json`.

## Messages types (appli pour répondre aux DM)

- En ligne sur `/messages/` (ex. https://luffymalta.github.io/soirees-malte/messages/), à ajouter à l'écran d'accueil de l'iPhone.
- Les messages sont dans `messages/data.json`. On les modifie directement dans l'appli (réglages ⚙️ → Mode admin avec une clé GitHub « Contents : Read and write » sur ce repo) : l'appli enregistre ici et toute l'équipe voit la nouvelle version.
- Mettre entre [crochets] ce qu'il faut adapter avant d'envoyer : c'est surligné en rouge.
