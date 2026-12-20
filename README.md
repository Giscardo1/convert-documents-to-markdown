# convert-documents-to-markdown

*[English version](README.en.md)*

Skill per Claude Code che converte in Markdown PDF digitali, PDF scansionati, foto di pagine, documenti Office ed
EPUB. **La conversione avviene tutta sul Mac, senza rete**: nessuna pagina viene mandata a servizi di OCR online.
Attenzione però: quando in Claude Code chiedi a Claude di leggere il risultato, quel testo va ai server di Anthropic
come il resto della conversazione. Per documenti con dati identificativi di pazienti usa lo script dal Terminale
(più sotto, «Uso dal Terminale»): così resta tutto sul Mac.

- Le pagine con uno strato di testo si convertono da quello (Docling), senza OCR.
- Le pagine senza testo si leggono con l'OCR al livello scelto all'inizio: veloce, accurato oppure massimo.
- Al livello massimo quattro motori OCR leggono le stesse pagine; il testo di MinerU viene confrontato parola per
  parola con le altre tre letture. Una scheda di controllo in cima al file dice che cosa è stato aggiunto, corretto o
  segnalato. I numeri non vengono mai cambiati.

## Requisiti

- Mac con Apple silicon (M1 o successivo), macOS 14 o successivo; 16 GB di memoria consigliati (i motori lavorano uno
  alla volta).
- Circa 15 GB liberi: quattro ambienti Python e circa 9 GB di modelli, scaricati una volta sola.
- [Claude Code](https://docs.claude.com/en/docs/claude-code); per installare: rete, [uv](https://docs.astral.sh/uv/)
  e poppler (l'installatore li prende con Homebrew se mancano); Node.js 20+ solo per Word, PowerPoint ed Excel.

## Installazione

1. Scarica questa cartella.
2. Doppio clic su `installa.command` (la prima volta: tasto destro > Apri).

L'installatore copia la skill in `~/.claude/skills/convert-documents-to-markdown`, crea gli ambienti con le versioni
fissate nei file `requisiti-*.txt`, scarica i modelli e fa una prova finale senza rete. Una versione precedente va in
`~/.claude/skills-vecchie` con la data. Per installare senza Marker (vedi la licenza dei suoi modelli in
`THIRD_PARTY_LICENSES.md`): `SENZA_MARKER=1 ./installa.command`; il livello massimo userà le altre tre letture e la
scheda di controllo lo dirà.

## Uso in Claude Code

Basta chiedere, per esempio: «converti in Markdown questo PDF», «leggimi questa scansione», «estrai il testo da
queste foto». La skill guarda prima le pagine:

- se nessuna pagina va letta con l'OCR converte subito, senza domande;
- altrimenti fa due domande, una sola volta all'inizio, con il tempo previsto per ogni livello:
  - «Come leggo le N pagine scansionate?» **Accurata** (consigliata), **Veloce**, **Massima**;
  - «Nel livello massimo, quando i motori non concordano?» **Correggi in modo prudente** oppure **Solo segnala**.

Se nella richiesta il livello o il modo sono già detti («con la massima precisione», «solo segnala»), quella domanda
non viene fatta.

## Uso dal Terminale

```bash
S=~/.claude/skills/convert-documents-to-markdown/scripts/converti.py
python3 $S documento.pdf --analizza                       # quali pagine vanno lette con l'OCR, tempi previsti
python3 $S documento.pdf -o documento.md                  # livello accurato (predefinito)
python3 $S scansione.pdf -o s.md --livello massima --modo correggi
python3 $S a.pdf b.heic c.docx --outdir cartella/         # più file insieme
```

## I tre livelli (solo per le pagine lette con l'OCR)

| Livello | Motori | Tempo per pagina | Che cosa produce |
|---|---|---|---|
| Veloce | Docling + RapidOCR | circa 5 s | testo letto con l'OCR |
| Accurata | MinerU 4.4.6 più una seconda lettura con Docling + RapidOCR | circa 30 s | figure salvate con il testo che contengono; elenco finale dei passi che MinerU può aver saltato |
| Massima | MinerU, Docling + RapidOCR, LightOnOCR-2, Marker, uno dopo l'altro | 1,5-2 min, figure comprese | scheda di controllo; segni ⚠N; passi mancanti aggiunti in blocchi marcati |

Regole del livello massimo, tarate per sbagliare il meno possibile:

- un passo di almeno 6 parole che due letture concordi riportano e che manca nel testo di MinerU viene aggiunto
  come blocco marcato (modo «correggi») oppure segnato con ⚠N (modo «solo segnala»); un passo visto da una sola
  lettura finisce solo nella scheda;
- un accento mancante si aggiunge solo se due letture concordano; gli accenti non si tolgono mai; parole che
  differiscono solo per l'accento (e/è, si/sì, da/dà...) restano come sono;
- numeri, unità di misura e simboli non si cambiano mai: un numero che nessuna lettura conferma, oppure che due
  letture leggono in un altro modo, riceve ⚠N con le altre letture nella scheda;
- un passo del testo di MinerU che nessuna lettura conferma riceve ⚠N ma non viene tolto;
- il testo dentro le figure viene letto da tre motori; sotto la figura va la lettura più concorde, con i numeri letti
  in modo diverso, ma solo se almeno due letture concordano almeno in parte: una lettura isolata non cambia nulla.

Esempio di scheda, prodotta dalla skill su dati di prova inventati:

```markdown
## Scheda di controllo

*Lettura massima di 4 pagine in 5 min 2 s, modo «correggi»: testo guida MinerU; letture di controllo RapidOCR, LightOnOCR-2, Marker. Tutto letto su questo Mac.*

- Passi aggiunti: 1 · correzioni di accenti e lettere (applicate): 1 · segni «⚠» nel testo: 1
- Pagine con accordo basso fra i motori, da ricontrollare per intero: 2
- Passi letti da una sola lettura di controllo, non inseriti: 1

### Segni nel testo

| ⚠ | Pagina | Tipo | Nel testo | Altre letture |
|---|---|---|---|---|
| 1 | 2 | numero | 58 | RapidOCR: 68 · Marker: 68 |

### Passi aggiunti

- p. 2 (LightOnOCR-2, RapidOCR): «Riferisce palpitazioni sporadiche dopo il caffè del mattino.»

### Passi letti da una sola lettura

- p. 4 (Marker): «Firma del medico»

### Correzioni applicate

- p. 3: attivita → attività (LightOnOCR-2, RapidOCR)
```

Nel testo il numero dubbio diventa `58⚠1` e il passo aggiunto è un blocco citato che comincia con
«**Passo mancante aggiunto**» (per una riga di tabella, subito sotto la tabella: «**Riga mancante nella tabella
sopra**»).

## Altri formati

Word, PowerPoint, Excel, OpenDocument, RTF, EPUB e CSV si convertono con AnyDoc. Le foto HEIC dell'iPhone vengono
trasformate in PNG prima della lettura. I PDF vengono sempre controllati su una copia: restrizioni tolte, struttura
danneggiata ricostruita, password chiesta in una finestra sul Mac, testo recuperato da un PDF troncato.

## Limiti

- Solo macOS su Apple silicon.
- L'OCR può sbagliare anche quando tutti i motori concordano: dosi, valori soglia e classi di raccomandazione vanno
  controllati sulla pagina originale.
- Provata su articoli scientifici e linee guida in italiano e in inglese (66 pagine scansionate); non provata su
  testo scritto a mano.
- Il livello massimo è lento: un articolo scansionato di 8 pagine con 11 figure ha richiesto 16 minuti su un Mac
  con M2 e 16 GB (il motore più grande ha usato 3,4 GB di memoria).

## Come è stata provata

Metodo, risultati e limiti del banco di prova: [docs/banco-di-prova.md](docs/banco-di-prova.md).

## Licenza

Il codice di questa skill è distribuito con licenza Apache-2.0 (`LICENSE`). I motori vengono installati dalle loro
fonti ufficiali con le loro licenze: vedi `THIRD_PARTY_LICENSES.md`, in particolare le condizioni di MinerU e dei
modelli di Marker.
