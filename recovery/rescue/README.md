# Soccorso Revival in RAM

Se U-Boot, kernel e RootFS1 funzionano, il soccorso rimane disponibile anche quando manca la USB prevista. Per ripetere la verifica storica, a NAS spento isola i vassoi e scollega la USB operativa. Accendi normalmente **senza premere Reset**. Verifica l’identità SSH del dispositivo e l’accesso amministrativo predisposto. Se manca anche il soccorso, controlla il [percorso QNAP](../qnap-vendor/README.md).

## Coppia di manutenzione identificata nelle riletture RC11

La sola uImage del banco misurava 1 664 692 byte. RootFS1 occupava lo slot da 9 MiB. Conserva con i file del proprio NAS l’impronta della uImage e quella dell’intero slot RootFS1. Per i digest di regione conta anche il [riempimento del kernel](../nor-preflight/README.md).

## Cosa lega il soccorso alla USB

- Il [selettore della root](../../buildroot/full-system/direct-rootfs1/usb-root) cerca su USB una sola root ext4 con l’UUID atteso. Verifica `init` e moduli per il kernel in esecuzione prima del passaggio alla root in sola lettura.
- La variante con manutenzione associa anche l’UUID distinto di `p2` sullo stesso supporto e la chiave pubblica Ed25519 del manifest degli aggiornamenti. Il [packer](../../kit/pack-rescue.py) controlla il riferimento a `p2` in `p1`. Per LCD Net verifica anche coerenza di moduli, chiave di rilascio, identità Dropbear e chiave amministrativa.
- Sul banco **1.91-rc1 r4** il confronto offline con la root USB conservata ha confermato i due legami di identità e la chiave di rilascio della coppia RC11. La variante precedente con il solo avvio USB non basta a dimostrare la manutenzione di `p2`. L’[aggiornamento r4](https://github.com/LoreXaI/Revival-OS/blob/v1.91-rc1-r4/docs/evidence/v1.91-rc1/storage-r4.md) conserva il kernel LCD nella NOR e fornisce i moduli aggiornati tramite `p1`.

## Rientro in servizio

Se il supporto è integro, verifica offline GPT, UUID, moduli e chiavi prima di ricollegarlo a NAS spento. Per una prova di aggiornamento ancora aperta usa il [rollback associato al bundle](../../wiki/docs/flows/update-recovery.md#scegliere-il-percorso-di-recupero). Per una USB guasta conserva l’originale e lavora su una copia verificata. La sola immagine ext4 di `p1` non contiene la GPT o lo stato persistente di `p2`. Evita di collegare due copie con lo stesso UUID.

Prima di riammettere i dati controlla avvio, root in sola lettura, stato, accessi e servizi. La manutenzione della USB lascia separato il recupero del [volume SATA](../../wiki/docs/domains/storage.md#recupero-raid).
