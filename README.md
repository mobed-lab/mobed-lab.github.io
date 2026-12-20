# mobedlab.github.io

Static mirror of the public pages of https://mobed.yonsei.ac.kr (Lab_Board / lab-only and login pages excluded).

Pages: `index.html` (Home), `Research.html`, `Research2012.html`, `Publication.html`, `publication_past.html`, `People.html`, `People_alumni.html`, `Contact_us.html`.
PDFs served by `mobed_pages/pdf/index.php?name=X` on the original site are stored as `mobed_pages/pdf/X.pdf`.

## Re-sync from the live site

```
python -I tools/mirror.py <empty_out_dir>
```
then copy the output over this repo (keep `tools/` and `README.md`).
