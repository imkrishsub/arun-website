.PHONY: jobs discover cv cv-de cv-de-generic cv-in cv-all letter letter-de letter-all authorization authorization-de authorization-all desktop-build desktop-icons desktop-install desktop-quit

cv:
	python3 generate_cv.py --lang en

cv-de:
	python3 generate_cv.py --lang de

cv-de-generic:
	python3 generate_cv.py --lang de --generic

# English CV for applications in India: no photo, no Germany-specific lines.
cv-in:
	python3 generate_cv.py --lang en --market in

cv-all: cv cv-de cv-de-generic cv-in

# Speculative cover letters. For a named vacancy pass the details through, e.g.
#   python3 generate_cover_letter.py --lang de --company 'Muster GmbH' \
#       --recipient 'Musterstr. 1|50667 Köln' --role 'Sachbearbeiter Back-Office'
letter:
	python3 generate_cover_letter.py --lang en

letter-de:
	python3 generate_cover_letter.py --lang de

letter-all: letter letter-de

# One-page enclosure explaining the Chancenkarte's 20h/week search-phase limit
# and the two-week full-time trial, for readers who only know the headline.
authorization:
	python3 generate_work_authorization.py --lang en

authorization-de:
	python3 generate_work_authorization.py --lang de

authorization-all: authorization authorization-de

# Job feed for one city: searches the job boards and writes an Obsidian note.
# Needs SERPER_API_KEY in the environment for the web-search source.
CITY ?= Baesweiler
jobs:
	python3 -m jobsearch run --city "$(CITY)" $(if $(RADIUS),--radius $(RADIUS))

# Company finder: employers near CITY with a Personio job board, plus leads to read.
discover:
	python3 -m jobsearch discover --city "$(CITY)"

desktop-build:
	./scripts/desktop-build.sh

desktop-icons:
	APP_NAME='Arun.mur' APP_SLUG='arun-mur' ./scripts/desktop-icons.sh

desktop-install:
	./scripts/desktop-install.sh

desktop-quit:
	./scripts/desktop-quit.sh
