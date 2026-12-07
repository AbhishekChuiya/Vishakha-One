Vishakha One - Update 31: Phase 1 pending items

Extract over D:\Projects\VishakhaOne (replace files), then:
    python manage.py migrate
    python manage.py test
    python manage.py runserver 0.0.0.0:8080
Hard-refresh Chrome (Ctrl+F5).

- P1-49 Privacy notice and consent: first visit shows the notice; Content Manager > Privacy & Consent edits it, asks everyone again, downloads who accepted.
  The starting text is a draft. Please have Legal review it.
- P1-10 Pinned updates: tick "Pin to the top" when adding news.
- P1-36 Job filters: Department and Location drop-downs on Careers.
- P1-45 Content views: documents, brochures and videos opened are now counted; report shows "Most opened news, documents, videos and polls".
- P1-46 Report export: Excel and CSV on usage, polls/quizzes, event participants, recognitions and consent.
Local only; not deployed.
