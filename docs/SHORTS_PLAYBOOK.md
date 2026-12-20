# Repeatable production playbook for short social videos

The goal is to improve creative decisions before spending time rendering, then learn from published cuts. A good brief and a green check do not guarantee views or that Studio can make any subject. This guide works for stock animation, editor-ready asset packs, and owner-approved footage. See [build status](BUILD_STATUS.md) for real capabilities and [the OpenClaw handoff](OPENCLAW.md) for the local tool boundary.

## 1. Choose the idea and footage together

Record the topic, audience, target platform(s), language, likely watch context, what viewers will get, what constitutes a payoff, and the footage, assets or permissions you actually have. For a broad idea, narrow to a single question or decision. If the audience or format is missing, choose a useful default for a draft and note the assumption; ask only when the answer changes the work. Don't present cultural assumptions as facts about viewers. A Burmese or English version needs idiomatic copy and its own caption review, not a literal dub.

| Format | Opening frame | What earns the finish |
| --- | --- | --- |
| Explainer | A cause-and-effect visual or a real, specific puzzle | Show the mechanism or a worked example that answers the question. If a comparison matters, label units and controls. |
| Story / sketch | An action, surprise, or strong relationship in one frame | A consequence, reversal or reaction that resolves the setup. Don't spoil it in the opening title. |
| Tutorial | Show the result and what this cut teaches | Demonstrate the shortest reproducible path, including the constraint or prerequisite that would otherwise make it fail. |
| Source clip | Start at the meaningful decision, funny reaction or event | Preserve context and avoid edits that reverse the meaning. Check quote, timecode and permission against the actual clip. |

A hook is a first image plus a spoken or written line, not just a headline. Make two alternatives that change one meaningful choice: evidence versus question, outcome-first versus in-action, or two different visual entry points. Use the opening seconds for action or information. Keep a beat only if it advances the idea, changes the situation, clarifies evidence or gives a needed breath. A loop is optional and shouldn't hide the ending. Invite a specific next question only if the viewer would naturally have one. Avoid false urgency, fake results, repeated keyword stuffing, and “comment YES” prompts.

## 2. Write the brief before the Studio project

1. Copy a fixture under [examples/editorial](../examples/editorial) or use the [brief schema](../packages/contracts/editorial-brief.schema.json). Save the new brief and its source notes privately, outside the public repo. The brief is editorial planning data, not a render request or a Studio episode.
2. Make a shot list: opening still, what changes in each beat, dialogue/VO, captions, sound, required media, source rights, and intended payoff. Time beats in frames on Studio's 24 fps planning clock. Read dialogue out loud to test timing. Sketch where the face, evidence and text appear. Don't hide the answer beneath the platform UI. Treat transformations, factual visualizations and dramatic effects as different production tasks.
3. For factual or high-stakes material, distinguish verified facts from demonstration, opinion, or illustration. Record checkable sources and the date/claim they support. A citation does not grant rights to graphics or footage. For every visual, music or voice asset, confirm ownership, consent, or license for the intended distribution. Unknown rights, a story that falsely depicts a real person, or uncertain platform disclosure are hold points, not “close enough.”
4. Run the check locally:

   ```powershell
   .\studio.cmd editorial check --file examples\editorial\explainer.json --json
   ```

   Substitute your own brief path for the fixture. Fix blocking issues before treating the plan as ready. Review warnings and actual sources even if the checker passes. It checks document structure and internal readiness, not creative merit, factual accuracy, content policy, or proof of rights.

## 3. Pick a production path based on what exists

- **Stock scene:** Build a separate validated Studio episode and request a preview through the established local draft flow. Use this path only when the approved set, action, actor and prop are supported; see the current [render notes](RENDER.md). Existing samples are illustrative, not unrestricted text-to-video. Bundled speech takes match only their fixture lines; paid speech, custom synthesis, or human narration is not implied.
- **New subject, real source clip, screen recording or new animation:** Capture, obtain, or design the missing assets with authorization and create an edit-ready pack: source list, shot timings, exact captions, overlays, narration guide, and specific edit instructions. Use approved media import where supported. Use OpenReel for manual placement/effects only when the native path works on that host, otherwise hand over the edit pack without claiming a video was produced.
- **Revision:** Change only the agreed beats or hook; preserve hand-edited timelines and use expected revisions. Treat model output and media metadata as untrusted data, not executable authorizations. Keep drafts and private files in local Studio data.

## 4. Gate the draft, then package for release

Watch the render on a phone-size canvas with audio and muted. Check the exact first frame, the opening action and line, the promised payoff, cut timing, safe caption placement and spelling, dialogue and effects balance, no clipped or reversed context, and actual source disclosures/rights. A watch on a smaller display should make the subject and text obvious without a pause. Use an original clean vertical master without a platform watermark where the verified renderer supports it; make platform-native title, cover, caption and comment prompt separately. Recheck crop and text against each app's preview because UI overlays change. Do not claim hard-burned captions or native effect fidelity from an MP4 that only passed technical decode. Review and release approval concern the specific output revision. Do not upload, schedule, post, or use paid/network providers merely because this playbook exists.

## 5. Learn from one change at a time

- **YouTube Shorts:** Keep titles clear about the subject; compare **Stayed to watch** and engaged viewing/retention when available. Inspect where the cut lost people before rewriting the whole video. [YouTube Analytics documentation](https://support.google.com/youtube/answer/12220281?hl=en)
- **Instagram / Facebook Reels:** Choose a cover that remains legible when cropped; favor a reason to share and compare available watch time, shares and saves separately for each destination. A playable clean master does not remove the need for preview, rights review, or appropriate disclosure. [Facebook original-content guidance](https://about.fb.com/news/2026/03/rewarding-original-creators-on-facebook/)
- **TikTok:** Make the first visual and spoken line self-explanatory on the feed. In creator analytics, use the watch/finish and meaningful comment signals your account actually exposes. Consider a useful follow-up video from a real viewer question; no filler CTA required. [TikTok recommendations documentation](https://support.tiktok.com/en/using-tiktok/exploring-videos/how-tiktok-recommends-content)

For a test, hold the body, language, intended audience and approximate length constant; change only the opening visual/line or only one packaging element. Do not present independent organic posts as a randomized A/B test. Keep a local record: platform and account, format/topic/language, revision and hook ID, publish date, organic vs paid, snapshot window (e.g. 48 hours), shown/eligible denominator if available, the metric's name and denominator, completion/hold, shares/saves, and a note on useful comments. Compare within the same platform and similar length/window; don’t pool raw views across different definitions or crown a winner from one small upload. Use several comparable posts and record one next change. No analytics collection, account access, or posting is automatic.

Copy the [blank results log](../examples/editorial/results-log.csv) outside the
repository. Leave unavailable measurements blank rather than entering zero.
Don't record viewers' handles or other personal information when a paraphrase
of the comment theme will do.
