# Lecteur HPlayer2 (RastaOS 7.5.1) — fiche opérateur

> **v4, 17/12/2026** — v4 (relecture de Thomas) : la page web gère tous les médias, suppression
> comprise (§3, vérifié dans Chromium sur la page du profil `biennale`) ; plus d'options de
> démarrage `/boot` (l'opérateur passe par l'interface web, ce réglage relève de la documentation
> technique) ; rédaction reprise. v3 : QR code vers `http://10.0.0.1/`, ligne « navigateur en
> https ». Sources : HPlayer2 `master@ff443ce` (profil `biennale`, `core/interfaces/http2`),
> Pi-tools `2026` (webconf SYNC), knowledge `rpi/rpi3bplus-decode-ceiling-and-mpv-triage`.
> Ce cartouche disparaît du PDF.

## 1. Brancher

- **Écran** : câble HDMI. **Son** : sortie jack (toujours active), HDMI, ou carte son USB (elle
  peut se brancher lecteur allumé). **Câble réseau** : facultatif. **Clé USB** : facultative, ses
  médias sont lus avec ceux de la carte.
- Brancher l'alimentation : le lecteur démarre seul et **lit ses médias en boucle**. Il n'a
  aucun bouton.
- L'ordre d'allumage n'a pas d'importance : le lecteur détecte l'écran au démarrage, puis toutes
  les minutes.
- On peut couper le courant (au disjoncteur, chaque soir) sans risque pour le lecteur.

## 2. Se connecter

![http://10.0.0.1/](qr:http://10.0.0.1/)

- Chaque lecteur diffuse **son propre réseau Wi-Fi**, qui porte son nom (`player-NNN`, 5 GHz). Le
  mot de passe est communiqué à part : il ne figure pas sur cette fiche.
- Une fois connecté à ce Wi-Fi, **scanner le QR code** : il ouvre la page du lecteur.
- Deux pages :
  - `http://10.0.0.1` : médias, lecture, volume, planning ;
  - `http://10.0.0.1:4038` (webconf) : nom du lecteur, réseau, synchronisation.
- Par câble réseau : les mêmes pages, à l'adresse que le routeur a attribuée au lecteur.

## 3. Gérer les médias

- Page `http://10.0.0.1`, cadre **Files**. **Ajouter** : badge bleu **upload**, à droite du nom
  du dossier. Sur chaque fichier : **corbeille** rouge = supprimer, **crayon** jaune = renommer,
  **flèche** verte = télécharger ; **DMX** = conduite lumière, réservée au technicien.
- **Tous les médias présents sont lus, en boucle**, sous-dossiers compris, **par ordre
  alphabétique** : pour fixer l'ordre, nommer les fichiers `01_…`, `02_…`. Les dossiers cachés et
  la corbeille Windows sont ignorés.
- Ajouter, supprimer ou renommer un média relance la boucle depuis le début.
- `0_mire.mp4` est l'image de test livrée avec la carte : elle ne passe que si le lecteur n'a
  **aucun autre média**. On peut la laisser, ou la supprimer.
- **Format conseillé** : MP4 en **H.264**, **1080p au maximum** (au-delà, la lecture décroche),
  environ 10 Mb/s. Nombre d'images par seconde : voir §5.

## 4. Réglages

- Page `http://10.0.0.1` : **volume** ; **loop gap** = secondes de noir et de silence avant que
  la boucle reprenne (0 par défaut : enchaînement direct).
- **Planning** (cadre **Schedule**) : heures d'ouverture et de fermeture, jours, volume par jour,
  redémarrage automatique. Il reste **désactivé** tant qu'on ne l'active pas. Il a besoin de
  l'**horloge RTC** du lecteur : sans elle, le lecteur joue en permanence.
- **Lecteurs synchronisés** — page webconf, cadre **SYNC** : *interface* `eth0` (câble réseau)
  ou `wlan0` (clé Wi-Fi USB) ; *mode* `slave` (esclave), `master` (maître) ou `disable` (seul) ; *canal* : le même
  pour tout le groupe. **Un seul maître par groupe.**
- Sur le maître, **volume link** : `off` = chaque lecteur garde son volume ; `absolute` = le
  volume du maître s'applique à tous ; `relative` = le maître monte ou baisse tous les volumes
  d'autant.

## 5. Conseils

- **Images par seconde** : le lecteur sort en 1080p à 60 Hz. Une vidéo à 25 ou 50 images/s
  saccade à 60 Hz : faire passer la sortie en 50 Hz (réglage du technicien).
- Pour réutiliser un lecteur ailleurs : faire reflasher sa carte avec l'image de référence.

## 6. Dépannage

| Problème | Que faire |
|---|---|
| Écran noir ou « mode non pris en charge » | Éteindre puis rallumer l'écran : le lecteur le redétecte en une minute environ. Sinon, redémarrer le lecteur (couper puis remettre le courant). |
| Écran noir, mais la page du lecteur s'ouvre | Le lecteur a-t-il des médias ? Est-on hors des heures d'ouverture du planning ? L'horloge (RTC) est-elle à l'heure ? |
| La mire passe à la place du film | Le lecteur ne voit pas le film : est-il dans un dossier caché ? La clé USB est-elle branchée ? |
| La page ne s'ouvre pas : l'adresse est devenue `https://…` | Le lecteur ne répond qu'en `http` : taper `http://10.0.0.1` en entier, ou toucher « Continuer vers le site » si le navigateur le propose. |
| Pas de son | Le jack sort toujours le son. Les badges Jack, HDMI, USB en haut de la page montrent les sorties actives. Son HDMI absent : le technicien a pu le couper. Carte son USB : la rebrancher. |
| Un esclave n'est pas synchronisé | Même canal que le maître ? Un seul maître ? Clé Wi-Fi USB en place ? Sans maître ni clé, il joue seul. |
| Rien ne marche | Faire reflasher la carte avec l'image de référence. |
