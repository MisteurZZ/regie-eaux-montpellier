# Journal des changements

## 0.3.2 · 2 janvier 2027

- Report de 24 h ou ignorance de la correction liée à la double authentification, y compris après redémarrage.
- Bouton de reconnexion manuelle, sans nouvel e-mail automatique.
- Conservation des relevés locaux et des indicateurs de connexion et d’ancienneté pendant la pause.

## 0.3.1 · 31 décembre 2026

- Saisie du code reçu par e-mail dans Home Assistant lors de l’ajout ou de la reconnexion du compteur.
- Conservation en mémoire des cookies et du jeton validé pour les lectures suivantes.
- Suspension des demandes automatiques de code dès que la double authentification est détectée. Un nouveau code peut être demandé depuis le formulaire.
- Une nouvelle validation manuelle est nécessaire après expiration de la session ou redémarrage complet pour un compte protégé. La relève reste programmée à 05 h 15.

## 0.3.0 · 30 décembre 2026

- Suivi facultatif du solde, de la dernière facture, du dernier paiement et du mois de facturation prévu.
- Date et montant de la prochaine échéance avec une option indépendante.
- Cache local privé et lecture en arrière-plan après la synchronisation du compteur.
- Moyenne officielle, seuil et état du service d’alerte de la Régie, nature du dernier relevé.
- Outils locaux de contrôle des champs sans affichage des valeurs du contrat.

## 0.2.0 · 29 décembre 2026

La moyenne quotidienne tient désormais compte de la durée réelle entre les relevés. Vérifiez les seuils de vos automatisations qui utilisent cette moyenne.

- Moyennes sur 7 et 30 jours, volume ramené à 24 h et durée du dernier intervalle.
- Volume du mois précédent, comparaison à durée égale et coûts variables estimés du mois et de l’année.
- Dernière synchronisation réussie et alerte si le dernier relevé date de plus de 72 h.
- Détection de certains doublons sans bloquer la synchronisation à cause d’un ancien doublon.

**Mise à jour depuis la 0.1.7** — Conservez votre entrée et vos sources Énergie. Le seuil reste appliqué au volume brut par relevé. Pour le calculer sur 24 h, activez l’option dans **Configurer**. Aucun appel supplémentaire au portail.

## 0.1.7

Synchronisation à 05 h 15 à Paris, historique local et statistiques externes d’eau et de coût.
