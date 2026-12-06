# Developer A next steps

1. Confirm the backend/frontend contract v1.1 with Developer B.
2. Obtain a DeepSeek API key and confirm a model enabled for that account.
3. Copy `.env.example` to `.env` and set the key; never commit `.env`.
4. Run the service locally and test `/docs`.
5. Verify product catalogue prices with the team's agreed demo price list.
6. Test at least one message each in Malay, English, Chinese and mixed-language text.
7. Run prompt-injection cases and verify `meta.injection_detected=true` while payment verification stays false.
8. Obtain/create the 45 labelled synthetic messages. Appendix D in the uploaded handbook gives category counts and labels, but does not include all raw chat messages.
9. Run `evaluation/run_eval.py`, inspect failures and write actual measured results.
10. Share the backend URL and this handoff with Developer B.
