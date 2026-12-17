# Lecteur HPlayer2 (RastaOS 7.5.1) — fiche opérateur

> **v3, 17/12/2026** — v3 : QR code vers `http://10.0.0.1/` (§2), ligne « navigateur en https »
> (§7). Source de la page A4 (PDF, `render.py`). Sources : HPlayer2
> `master@4ad8c88` (profil `biennale`, `extra/boot/`, note de réutilisation 7.5.1), Pi-tools
> `2026@6355810`, Runbooks `rastaos-roles`, knowledge `rpi/rpi3bplus-decode-ceiling-and-mpv-triage`.
> Ce cartouche disparaît du PDF.

## 1. Brancher

- **Écran** en HDMI ; **son** sur le jack (toujours actif), l'HDMI ou une carte son USB (à chaud).
  **Ethernet** facultatif (DHCP). Une **clé USB** de médias est lue avec ceux de la carte.
- Mettre sous tension : le lecteur démarre seul et **lit ses médias en boucle**. Aucun bouton.
- Ordre d'allumage écran / lecteur indifférent : le lecteur renégocie l'HDMI au démarrage, puis
  surveille l'écran toutes les minutes. Coupure au disjoncteur chaque soir : sans risque
  (système en lecture seule).

## 2. Se connecter

![http://10.0.0.1/](qr:http://10.0.0.1/)

- Chaque lecteur émet **son propre Wi-Fi** : nom = nom du lecteur (`player-NNN`), 5 GHz. Le mot de
  passe est fourni à part, jamais écrit ici. Connecté, **scanner le QR code** : il ouvre la page
  du lecteur.
- **Médias, lecture, volume, planning** : `http://10.0.0.1` · **Nom, réseau, synchro** (webconf) :
  `http://10.0.0.1:4038`. Par câble : mêmes pages, à l'adresse donnée par le routeur.

## 3. Mettre les médias

- Page `http://10.0.0.1`, cadre **Files** : badge **upload** sur l'en-tête du dossier. Cette page
  ne supprime pas (profil Biennale) : retirer un média = en ssh, ou reflasher la carte.
- **Tout média présent est lu, en boucle**, sous-dossiers compris, **dans l'ordre alphabétique du
  chemin** : nommer `01_…`, `02_…`. Dossiers cachés et corbeille Windows ignorés.
- Un média ajouté ou retiré relance la boucle depuis le début ; un autre fichier, jamais.
- La mire `0_mire`, livrée avec l'image, ne joue que si la carte n'a **aucun autre média** :
  inutile de l'effacer.
- **Format** : MP4 **H.264, 1080p au plus** (au-delà le lecteur décroche), ~10 Mb/s ; cadence
  assortie à l'écran (§6).

## 4. Réglages (interface web)

- **Volume** ; sur un maître, *volume-link* : `off` · `absolute` (règle tout le groupe) · `relative`.
- **loop-gap** : secondes de noir et de silence entre deux tours (0 par défaut).
- **Planning** (ouverture, fermeture, jours, redémarrage) : **désactivé** tant qu'on ne l'active
  pas ici ; **exige l'horloge RTC**, sans elle le lecteur reste ouvert.
- **Synchro** (webconf, **SYNC**) : *interface* `eth0` (câble) ou `wlan0` (clé Wi-Fi) · *mode*
  désactivé / esclave / maître · *canal* (réseau `synclink-<canal>`). **Un maître par groupe**.

## 5. Options de démarrage — `/boot/hplayer2.conf`

Carte SD dans un ordinateur, partition `boot`, fichier texte, relu à chaque démarrage. Sans
fichier : lecteur seul, tous les médias en boucle.

```ini
[player]
profile = biennale  ; default = lecteur générique
[sync]              ; absent = lecteur seul
iface = eth0        ; eth0 | wlan0 | wlan1 | auto
role  = master      ; master | slave | none
wall  = yes         ; mur d'écrans : image par image
[schedule]
enabled = yes       ; planning actif dès le 1er démarrage
[interfaces]
nowde = yes         ; module radio Nowde (USB) ; inactif sans module
radar = yes         ; one-shots radar, médias dans oneshot/ (défaut : no)
dmx   = yes         ; DMX sur adaptateur FTDI (défaut : no)
```

Une faute de frappe ne bloque jamais le démarrage : la clé est ignorée et signalée. Les horaires
écrits ici ne servent qu'au **premier** démarrage : ensuite, ce que l'interface web a enregistré
gagne (§7).

## 6. Recommandations

- **Cadence** : l'image sort en 1080p 60 Hz ; un média à 25 ou 50 i/s veut le mode 50 Hz (CEA 31),
  sinon il saccade. Changement par le technicien.
- Un groupe synchronisé = un maître, un canal. Un lecteur sans maître joue seul.
- Réutiliser un lecteur : le **reflasher** avec l'image de référence (préféré).

## 7. Dépannage

| Symptôme | À faire |
|---|---|
| Écran noir ou « mode non pris en charge » | Éteindre / rallumer l'écran (renégociation en ~1 min) ; sinon redémarrer le lecteur. |
| La mire joue au lieu du film | Le film est-il dans un dossier caché, ou ailleurs que sur la carte / la clé ? |
| Écran noir, lecteur joignable | Médias présents ? Planning fermé ? Horloge (RTC) juste ? |
| Page `10.0.0.1` injoignable, le navigateur a mis `https://` | Le lecteur ne sert que `http` : taper `http://10.0.0.1` en entier, ou toucher « Continuer vers le site » si le navigateur le propose. |
| Pas de son | Jack toujours actif ; HDMI peut-être coupé (réglage audio) ; carte USB rebranchée ? |
| Esclave non synchronisé | Même canal ? Un seul maître ? Clé Wi-Fi en place ? Sans elle, il joue seul. |
| Réglage de `/boot` sans effet | L'interface web a déjà enregistré : arrêter le lecteur, effacer `/data/hplayer2-biennale.cfg`, redémarrer. |
| Rien ne marche | Le reflasher avec l'image de référence. |
