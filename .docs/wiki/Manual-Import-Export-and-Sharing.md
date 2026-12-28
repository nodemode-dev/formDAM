# Manual: export, print and sharing

Importing is on [[Manual-Library]]. This page covers everything that sends items out.

## Download

The viewer's **Download** saves the item itself. On Android, Download opens Android's save sheet (ACTION_CREATE_DOCUMENT), so you choose where it goes: the device, an SD card or a cloud provider.

## Export

Select items, then **Export...** (selection bar or right-click).

1. Choose the **Format** (JPEG, HEIC, PNG, TIFF or WebP) and **Quality** (40 to 100, not for PNG or TIFF), or tick Export unmodified originals (no edits, original format). **Size**: Full Size, Long Edge, Short Edge, Width or Height, in Pixels.
2. **File Name**: keep the names or use a template; **Subfolders**: None, Year / Date, Year / Month, Place or Album.
3. **Metadata**: All metadata, Copyright and contact only, or None; **Include location** (off strips GPS); Write an XMP sidecar beside each file.
4. Press Export and choose the folder (**Export to**). A notice says how many were exported and where.

PDFs are rebuilt without their metadata when shared. When a PDF holds something formDAM cannot rebuild safely, it asks whether to flatten it: every page becomes a 150 dpi picture in a new PDF with no metadata, and its text can no longer be selected. Nothing is flattened unless you agree.

**Workflows**: a workflow runs saved steps over the selection (a metadata template, keywords, rating, rename, sidecars and more). New Workflow, Add Step, Remove step; Delete workflow removes one.

## File info and metadata templates

**File Info...** edits IPTC fields for one or many items: Description (Headline, Caption, Alt Text (Accessibility), Extended Description, Keywords), Creator & Rights (Creator, Creator Job Title, Credit Line, Copyright Notice, Copyright Status, Rights Usage Terms, Copyright Info URL, Contact), Location & Status (Place, City, Country, ISO Country Code, Event, Job Identifier, Instructions, People Shown, IPTC Subject and Scene Codes). Fill empty fields or Replace. **Save Metadata Template** keeps a set; **Apply Template...** applies one. **Read Metadata from Files** reloads what the files carry.

## Contact sheets and print

**Contact Sheet...** lays out a selection with captions on pages (Paper, Layout, Margins), saved as a PDF. **Print...** prints Borderless or Normal, with captions, or saves the PDF.

## Web gallery

**Web Gallery...** writes a self-contained gallery folder (Save the gallery in) to put on any web host. Location is left out unless you include it.

## Encrypted packages

Sharing in formDAM never opens a server. **Share as Encrypted Package...** (Share Album as Encrypted Package... for an album) makes an AES-256 encrypted zip with scrambled file names, protected by a password: give it a Title, choose Include location, Create Package and Save to a place; Copy Password and send the password separately (Mail, Messages or AirDrop on a Mac). The receiver uses **Open Shared Package**, types the password they were given, and the items arrive as a new album or a Shared Album, Stacked if you like. Album Notes travel with shared albums.

## Sync and the Shared Library

**Sharing** (Pinned), Sync & Shared Library:

- **Sync This Library** into a **Sync folder** that your own sync client carries; Sync Now runs a pass. Private items never leave.
- **Shared Library**: on this network, family members' computers take part (On (this computer takes part)). This computer is called by a name; Add Device, share the **key** (Show Key, New Key, Use Key, Paste a key from another family member). Move items to the Shared Library or back to the Personal Library; filter by In Personal Library, In Shared Library or Both Libraries. An original over 1 GB (a long video, for example) stays on the computer that has it, and the Sharing page counts the items it could not receive.

## Related

[[User-Manual]] · [[Manual-Vault-and-Privacy]] · [[Manual-Android]]
