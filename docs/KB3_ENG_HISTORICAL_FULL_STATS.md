# ENG historical full counts – research-only intake

2026-12-19: owner verified the original 1140-match cohort and the 18-match plan in UserLAnd.
Pilot run 50545888491: 18 stats reads, 18 validated; fouls and corners 18/18, shots fields 0/18.
Diagnostic run 50547124795: 3 stats reads, all four paired fields 3/3 after parser correction. Owner accepted the remaining 1137 stats reads and possible costs. No shots/events/cards routes, redirects or retries. Existing one-shot pilot and diagnostic reservations remain immutable.

The full collector binds the exact original cohort and plan, validates the diagnostic receipt and retains its three observed rows. The other 1137 fixtures are partitioned chronologically into five batches of 190 and one of 187. Each batch reserves its own immutable tag before reading, saves ciphertext separately, and stops on non-200 or invalid transport/response. A reservation is never reset, even after an interrupted run. No automatic replay. Any incomplete reserved batch requires separate reconciliation before a new scoped action. The existing environment reviewer and existing public recipient are used. The six packed input chunks are environment secrets; no private data is committed. A seven-day ciphertext retention window allows local transfer.

UserLAnd setup: copy the two Python collectors and the owner setup script from the reviewed commit into a private directory. Run the setup with original plan, cohort, decrypted diagnostic report and existing public fingerprint. Approve the new workflow as the existing owner. Download the six ciphertext artifacts, decrypt with the existing local key, and use `combine` with the original plan, cohort, diagnostic report and the directory of decrypted batch JSONs. Any reported partial collection is not a full acceptance.

The combined dataset is research-only, native All period, not independently certified for 90 minutes. It must not be used to train, tune, evaluate the protected ENG TEST, or deploy production changes. Separate period-definition evidence and chronological no-leak benchmark review are required. No costs asserted to be zero. No provider calls occur in offline tests, setup or combine.
