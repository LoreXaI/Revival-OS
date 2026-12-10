# Verifica locale dei bundle con SWUpdate

Il profilo di riferimento RC25 usa SWUpdate 2024.12.1 e le patch del pacchetto Buildroot 2025.02.20. La candidata per la distribuzione usa SWUpdate 2026.12, che dichiara l’eccezione OpenSSL. Firma RSA PKCS#1 v1.5 con SHA-256 e digest di ogni membro dichiarato sono obbligatori. Il parser è libconfig e l’unico handler del profilo è il `dummy` nativo, che consente la verifica senza una destinazione scrivibile. La CLI resta locale. U-Boot usa il backend in RAM. Web server, download, Suricatta, Lua, CMS, script di pacchetto, raw, MTD e archivio sono esclusi. [SWUpdate 2024.12, immagini firmate](https://sbabic.github.io/swupdate/2024.12/signed_images.html) · [SWUpdate 2026.12, licenza](https://github.com/sbabic/swupdate/blob/2026.12/README.md#license)

Il servizio chiamante usa un file di configurazione fidato e una directory privata e corta per `TMPDIR` e `RUNTIME_DIRECTORY`. Anche in modalità `-c`, SWUpdate apre temporaneamente socket UNIX per controllo e progresso. Su Linux il notifier interno usa anche un socket astratto. La directory privata protegge gli socket associati a percorsi su filesystem. La presenza di `libubootenv` deriva dalle API interne per le variabili e resta necessaria anche con il bootloader persistente disabilitato.

Il chiamante verifica i membri ammessi, l’ordine e la sintassi dello `sw-description`, la provenienza del bundle e la compatibilità applicativa. SWUpdate autentica la descrizione e i payload che elenca. Un membro CPIO aggiuntivo non elencato può essere accettato dal verificatore generico. Il chiamante rifiuta tali archivi e applica le proprie regole di installazione, persistenza e versione. Le chiavi usate nel banco sono effimere.

## Build e staging

Riunire in `ARCHIVES` i file `swupdate-2024.12.1.tar.gz`, `libconfig-1.7.3.tar.gz`, `json-c-0.18.tar.gz`, `yaml-0.2.5.tar.gz` e `libubootenv-0.3.6.tar.gz`. Il builder legge gli hash dalle ricette della Buildroot fissata e applica le relative patch SWUpdate. Usa una toolchain ARMv5 glibc e il prefisso `usr` del sysroot OpenSSL 3.5.9 già compilato per la dashboard.

```sh
bash buildroot/full-system/swupdate/build-minimal.sh \
    "$BUILDROOT_2025_02_20" "$ARM_BUILDROOT_HOST" "$ARM_OPENSSL_USR" "$ARCHIVES" "$NEW_STAGING"
python3 buildroot/full-system/swupdate/test-signed.py \
    "$NEW_STAGING/runtime/bin/swupdate" "$BUILDROOT_TARGET" "$NEW_STAGING/runtime/lib" --qemu "$QEMU_ARM"
sh buildroot/full-system/swupdate/install-staged.sh "$NEW_STAGING/runtime" "$STAGED_ROOT"
```

Per la candidata pubblica, salvare l’archivio del commit del tag 2026.12 come `swupdate-2026.12.tar.gz` in `ARCHIVES` ed eseguire gli stessi passi con `REVIVAL_SWUPDATE_VERSION=2026.12` nell’ambiente del primo comando. Le quattro dipendenze restano fissate alle stesse versioni. Il builder controlla l’archivio con il digest in `swupdate-release.hash` e compila il sorgente del tag. [Archivio del commit](https://codeload.github.com/sbabic/swupdate/tar.gz/acf4554c03fff0cec9564e3c257990156959c7d4) · [Digest](swupdate-release.hash)

Il manifest copre versione, configurazione, ELF e librerie. L’installer verifica ARMv5 EABI, il loader glibc soft-float, le dipendenze e l’assenza di RPATH. Installa in `/usr/libexec/revival/swupdate` senza init script. Riusa la `libcrypto.so.3` di sistema quando coincide byte per byte con il runtime verificato. Altrimenti la installa nel percorso privato. Il chiamante passa come `LD_LIBRARY_PATH` soltanto `/usr/libexec/revival/swupdate/lib`.

| Componente ARMv5 RC25 di riferimento dopo strip | Byte |
| --- | ---: |
| `swupdate` | 157.688 |
| `libconfig.so.11` | 42.212 |
| `libjson-c.so.5` | 54.800 |
| `libubootenv.so.0` | 21.732 |
| `libyaml-0.so.2` | 99.604 |
| Totale con OpenSSL riusata | 376.036 |
| `libcrypto.so.3` privata se necessaria | 3.733.552 |

Il banco ARM926 ha accettato un bundle con due payload firmati. Ha respinto chiave errata o mancante, firma mancante, descrizione modificata, payload modificato con CRC CPIO ricalcolato, digest mancante e handler raw, senza creare il percorso dichiarato. Il test esegue il binario ARM in emulazione su copie locali.

Il contenitore per aggiornare la root USB usa lo stesso verificatore SWUpdate con un descrittore dedicato e lo stesso formato Ed25519 già adottato per l'immagine di sistema. [Preparazione e soccorso USB](../../../docs/releasing.md)

## Confronto nel perimetro Revival

| Strumento | Ruolo |
| --- | --- |
| SWUpdate | Verifica locale di un contenitore CPIO firmato e dei digest dei contenuti dichiarati. Il profilo Revival lascia al chiamante le regole applicative e l’attivazione. [Documentazione 2024.12](https://sbabic.github.io/swupdate/2024.12/signed_images.html) |
| RAUC | Gestisce bundle SquashFS firmati, slot, selezione del target e integrazione con l’avvio. Il profilo kernel di partenza ha SquashFS modulare e loop e Device Mapper disabilitati. Diventa una scelta più naturale quando Revival adotta slot gestiti. [RAUC 1.13](https://rauc.readthedocs.io/en/v1.13/basic.html) |
| opkg | Gestisce installazione, rimozione e dipendenze di pacchetti IPK. È pensato per un filesystem con gestione dei pacchetti. Revival mantiene una root immutabile e applicazioni versionate sulla partizione di stato. [Ricetta ufficiale OpenWrt](https://git.openwrt.org/openwrt/openwrt/tree/?path=package%2Fsystem%2Fopkg%2FMakefile) |
