# Keeping examples public

Use invented inputs with independently calculated answers. Keep all real job
material elsewhere, including extracts, screenshots, source lists and logs.
A public push publishes every commit immediately, even if CI later fails.

1. Stage only the paths you intend to publish. Inspect `git diff --cached`,
   including paths, comments, tests and any new file. Check the commit message
   and author address too. Leave any uncertain material out.
2. After reviewing a changed file, run `shasum -a 256 path/to/file` on its
   final contents and replace just its line in `PUBLIC.sha256`. Use the
   repo-relative path and two spaces between hash and path. Stage the manifest.
3. Run `python3 public_check.py` on the index and
   `python3 -m unittest discover -s tests -v`. Run both again after any change.
   Get a second reader to check the diff and the inputs before pushing.

The manifest limits the index to exact reviewed files. It catches even a single
changed figure or a name the checker has never seen. A second check rejects
common signs of job data. Neither can tell whether an arbitrary number was
invented if someone deliberately approves new content. Never regenerate the
whole manifest to clear a failure. CI checks the same files on pushes and pull
requests. It cannot take back a disclosure.
