# Registry contract

Read CCE_MEDIA_REGISTRY and CSE Sheet1 by header. Match CONTENT_ID, OFFER_ID and CONTENT_TYPE. Require exactly one CCE row for each style and one CSE row. Follow only the Google Docs ID in SEO_DOC.

Read PE_ACCOUNT_ID from the Posting Engine ACCOUNT_REGISTRY before planning. The observed canonical values were ACC_001 through ACC_004. The adapter checks that each configured value occurs exactly once. The older Edit Room calendar used CC_ACC_01 through CC_ACC_04 and is not the account authority for this skill.

Read destination Sheet1 by header. Require each field once. Write only complete new records.

| Header | Value |
| --- | --- |
| CONTENT_ID, OFFER_ID | Verified source identity |
| STYLE_ID | Verified style |
| PE_ACCOUNT_ID | Verified Posting Engine account ID |
| CONTENT_DATE | Allocated IST date |
| POSTING_TIME | Style time in IST |
| CONTENT_NAME | Source CONTENT_TYPE for new records; preserve the existing value when reconciling a matching record |
| MEDIA_LINK | Verified Drive file link for this style |
| CAPTION | Comment followed by the exact CTA |
| CTA | Exact source keyword |
| HASHTAGS | Source hashtags in order, first occurrence retained |
| MUSIC | Blank |
| STATUS | REEL |
| COMPLETED_AT, COMPLETION_EVIDENCE | Blank for new rows |

The logical key is CONTENT_ID, OFFER_ID, STYLE_ID and PE_ACCOUNT_ID. Preserve matching records and their downstream fields. Unknown statuses or conflicting values require review. The configured consumed statuses must come from the verified Posting Engine contract.

The SEO parser accepts a standalone CTA keyword, labeled `CTA`/`CTA Keyword` and `Caption` fields, and a `Hashtags` field in separate Google Docs paragraphs. A caption field must be `Comment` followed by the same exact keyword as the CTA field. It preserves keyword case, Unicode hashtags and first-occurrence hashtag order. Conflicting CTA/caption values, missing hashtags or an unclear layout require review; no keyword is inferred.

Dates and times are written as native Sheets serial values with date and time formats on the new cells. The workbook locale and timezone remain unchanged.
