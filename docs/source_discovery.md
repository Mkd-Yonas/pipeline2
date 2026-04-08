# Source Discovery and Approval Registry

Production source registry for the Keural Foundation Model pretraining pipeline.
All datasets must be documented and approved before inclusion in the final corpus.

---

## Falcon-RefinedWeb

- **name:** falcon-refinedweb
- **provider:** tiiuae
- **URL:** https://huggingface.co/datasets/tiiuae/falcon-refinedweb
- **License:** ODC-By 1.0
- **Domain type:** English
- **Expected language:** English
- **Raw size:** 1.68 TB

**Expected usefulness:**
- Pretraining corpus for large language models
- Contains large-scale filtered web text suitable for general language modeling and instruction tuning preparation

**Risks:**
- Residual duplicated documents despite deduplication
- Possible inclusion of harmful or biased content typical of web-scale corpora
- May contain sensitive information such as emails, phone numbers, or IP addresses

**Approved for production:** Yes, but it is not clear whether or not copyrighted text is included and its commercial use.

---

## Openwebtext

- **name:** openwebtext
- **provider:** segyges
- **URL:** https://huggingface.co/datasets/Skylion007/openwebtext
- **License:** MIT
- **Domain type:** English
- **Expected language:** English
- **Download size:** 6.37 GB

**Expected usefulness:**
- Human-like internet writing style
- Improves conversational and Q&A patterns
- Adds diversity to web corpus
- Useful for general language modeling

**Risks:**
- High noise and quality variance
- Contains informal and biased content
- Possible duplication with other web datasets
- Includes sensitive or unsafe text

**Approved for production:** Yes (low-weight diversity dataset)

---

## Namuwiki-extracted

- **name:** namuwiki-extracted
- **provider:** heegyu (HuggingFace dataset contributor)
- **URL:** https://huggingface.co/datasets/heegyu/namuwiki-extracted
- **License:** Unclear / Not explicitly specified (NamuWiki content may have restrictions)
- **Domain type:** Korean
- **Expected language:** Korean
- **Raw size:** 2.5 GB
- **Size after creation:** ~4 GB
- **Format:** parquet

**Expected usefulness:**
- Cleaned wiki-style corpus (markup removed, text extracted)
- Useful for Korean language model pretraining
- Covers diverse domains (history, science, culture, entertainment)
- Can be used as supplementary dataset for multilingual models

**Risks:**
- Informal / non-standard writing style (community-edited content)
- Potential bias and subjectivity
- Mixed content quality across documents
- Contains entertainment / low-information pages
- Possible duplicate or near-duplicate entries
- Licensing ambiguity (commercial use unclear)

**Approved for production:** Yes, but requires caution due to licensing ambiguity and inconsistent content quality.

---

## arxiv-tex-corpus-full

- **name:** arxiv-tex-corpus-full
- **provider:** KiteFishAI
- **URL:** https://huggingface.co/datasets/KiteFishAI/arxiv-tex-corpus-full
- **License:** MIT
- **Domain type:** Science
- **Expected language:** English
- **Raw size:** 2.63 GB
- **Format:** json

**Expected usefulness:**
- High-quality scientific corpus for LLM pretraining
- Suitable for mathematical reasoning, scientific text modeling, long-form structured text learning
- Contains LaTeX-rich structure useful for code-like syntax learning and formal reasoning

**Risks:**
- License mismatch risk: dataset is MIT licensed, but underlying arXiv papers may have individual copyright restrictions
- Highly technical → domain bias (not general-purpose language)
- Contains LaTeX markup → requires preprocessing
- No guarantee of deduplication, normalization, or formatting consistency
- arXiv allows distribution, but commercial reuse may be ambiguous

**Approved for production:** Yes, but requires strong quality filtering and downstream deduplication due to noisy web data and unclear licensing constraints.

---

## github-top-code

- **name:** github-top-code
- **provider:** ronantakizawa
- **URL:** https://huggingface.co/datasets/ronantakizawa/github-top-code
- **License:** MIT
- **Domain type:** Code
- **Expected language:** English
- **Raw size:** 2.38 GB
- **Format:** parquet

**Expected usefulness:**
- High-quality dataset for code LLM pretraining, code generation/completion, code understanding tasks
- Rich metadata enables filtering by popularity (stars), developer-level analysis, language-specific training

**Risks:**
- Dataset claims permissive licenses only, but relies on correct GitHub license detection → potential misclassification risk
- May contain insecure coding patterns, outdated libraries/deprecated APIs, project-specific hacks
- Skewed toward popular repositories and top developers — not representative of general coding practices

**Approved for production:** Yes, with conditions — provided that license verification and security filtering are enforced.

---

## cc_news

- **name:** ccnews
- **provider:** Stanford OVAL (stanford-oval)
- **URL:** https://huggingface.co/datasets/stanford-oval/ccnews
- **License:** Unknown / not clearly specified
- **Domain type:** English
- **Expected language:** English
- **Size:** ~100M – 1B samples
- **Format:** parquet

**Expected usefulness:**
- Large-scale news dataset suitable for text classification, question answering, text generation
- Provides structured and relatively formal language
- Useful for improving factual tone and readability in LLMs
- Contains diverse global news coverage across multiple languages

**Risks:**
- Licensing is unclear → potential commercial usage risk
- Possible duplication with web-based corpora (e.g., RefinedWeb)
- News domain bias (formal tone, limited diversity)
- May contain biased or region-specific narratives

**Approved for production:** Yes, with caution (license verification and deduplication required)

---

## Open-Web-Math

- **name:** open-web-math
- **provider:** open-web-math (Keir et al.)
- **URL:** https://huggingface.co/datasets/open-web-math/open-web-math
- **License:** ODC-By 1.0
- **Domain type:** Science (Mathematics)
- **Expected language:** English
- **Raw size:** ~tens of GB (≈14B tokens scale)
- **Format:** parquet

**Expected usefulness:**
- High-quality mathematical web corpus for LLM pretraining
- Contains math-heavy text including LaTeX expressions
- Suitable for mathematical reasoning, symbolic understanding, problem-solving capability
- Improves performance on math benchmarks and structured reasoning tasks
- Cleaner than general web corpora due to math-focused filtering

**Risks:**
- Domain bias toward mathematics (not general-purpose language)
- Contains LaTeX and markup → requires normalization
- Possible duplication with other web-based datasets
- May include noisy or partially formatted mathematical expressions
- Limited diversity outside math domain

**Approved for production:** Yes (high-quality domain-specific dataset; requires normalization and deduplication)

---

## Wikipedia-korean-20240501

- **name:** wikipedia-korean-20240501
- **provider:** lcw99
- **URL:** https://huggingface.co/datasets/lcw99/wikipedia-korean-20240501
- **License:** Apache-2.0
- **Domain type:** Korean (Encyclopedia)
- **Expected language:** Korean
- **Raw size:** ~724 MB
- **Format:** parquet

**Expected usefulness:**
- High-quality Korean encyclopedia corpus for LLM pretraining
- Contains well-structured and fact-based text
- Suitable for factual knowledge acquisition, explanation and definition tasks, structured language understanding
- Improves consistency and correctness in Korean outputs
- Widely used in Korean LLM training pipelines

**Risks:**
- Domain bias toward formal and encyclopedic writing
- Limited conversational or colloquial language
- Potential duplication with other web-based datasets
- Coverage skewed toward notable entities and topics

**Approved for production:** Yes (high-quality and reliable Korean corpus)

---

## Starcoderdata

- **name:** starcoderdata
- **provider:** BigCode (HuggingFace)
- **URL:** https://huggingface.co/datasets/bigcode/starcoderdata
- **License:** BigCode OpenRAIL-M
- **Domain type:** Code (multilingual programming languages)
- **Expected language:** Multi (Python, C++, Java, JavaScript, etc.)
- **Raw size:** ~311 GB
- **Format:** parquet

**Expected usefulness:**
- Large-scale code dataset collected from GitHub repositories
- Suitable for code generation, code completion, program understanding, tool-use reasoning
- Includes real-world code with comments, documentation, and metadata
- Provides diverse programming languages and coding styles

**Risks:**
- Contains mixed content (code + comments + documentation)
- Possible inclusion of low-quality or incomplete code snippets
- License constraints under OpenRAIL-M (usage restrictions apply)
- May include insecure or outdated coding patterns
- Data is not fully deduplicated across repositories

**Approved for production:** Yes, with conditions — license compliance and filtering recommended.

---

## peS2o

- **name:** peS2o
- **provider:** AllenAI
- **URL:** https://huggingface.co/datasets/allenai/peS2o
- **License:** ODC-By
- **Domain type:** Science / Academic Papers
- **Expected language:** English
- **Raw size:** ~42B whitespace-separated tokens
- **Format:** dataset script / document field with text

**Expected usefulness:**
- Large-scale English scientific corpus for LLM pretraining
- Derived from Semantic Scholar Open Research Corpus (S2ORC)
- Suitable for scientific text modeling, factual knowledge acquisition, long-form structured text learning, reasoning over academic prose
- Includes both full-text papers (s2orc) and title-abstract documents (s2ag)

**Risks:**
- Strong domain bias toward academic and scientific writing
- Conversational and general web style coverage is limited
- Dataset viewer is disabled because loading requires arbitrary Python code execution
- Some documents are abstracts rather than full papers
- Downstream deduplication and normalization are still recommended

**Approved for production:** Yes, with conditions — high-quality science corpus, but should be used as a domain-specific component rather than a general web backbone.

---

## oscar_ko_only

- **name:** oscar-ko-only
- **provider:** lcw99 (derived from OSCAR / Common Crawl)
- **URL:** https://huggingface.co/datasets/lcw99/oscar-ko-only
- **License:** Open (Common Crawl based)
- **Domain type:** Korean Web Text
- **Expected language:** Korean
- **Raw size:** 6.97 GB
- **Format:** parquet
- **Number of documents:** 3,675,420

**Expected usefulness:**
- Medium-scale Korean web corpus for LLM pretraining
- Suitable for web-style Korean language modeling, informal and diverse text exposure, complementing curated datasets (AIHub, Wikipedia)
- Provides real-world web text distribution

**Risks:**
- Contains noise typical of web crawl data (boilerplate, formatting issues)
- Potential duplication across documents
- Less structured compared to curated datasets (AIHub)
- May include low-quality or partially corrupted text
- Requires strong filtering and deduplication

**Approved for production:** Yes, with conditions — recommended as a web diversity supplement, not a primary high-quality corpus.

---

## KOREAN-WEBTEXT

- **name:** korean_webtext
- **provider:** HAERAE-HUB
- **URL:** https://huggingface.co/datasets/HAERAE-HUB/KOREAN-WEBTEXT
- **License:** Not clearly specified (requires caution for commercial use)
- **Domain type:** Korean (Web Text)
- **Expected language:** Korean

**Expected usefulness:**
- Provides real-world Korean web distribution (blogs, articles, informal text)
- Suitable for general language modeling and improving natural Korean fluency
- Complements structured datasets such as Wikipedia and AIHub corpora
- Helps reduce overly formal or rigid language generation
- Document-level structure (not sentence-fragmented)

**Risks:**
- Relatively small scale (~1B tokens or less)
- Not sufficient as a primary corpus
- Potential noise typical of web data
- Licensing is not clearly specified

**Usage strategy:** Use as a supplementary dataset (low weight); recommended contribution 5–10% of Korean domain.

**Approved for production:** Yes (low-weight diversity dataset)

---

## codeparrot-clean

- **name:** codeparrot-clean
- **provider:** Hugging Face
- **URL:** https://huggingface.co/datasets/codeparrot/codeparrot-clean
- **License:** Permissive (filtered GitHub code)
- **Domain type:** Code (Python-centric)
- **Expected language:** Programming languages (mainly Python)
- **Raw size:** ~tens of GB
- **Format:** parquet

**Expected usefulness:**
- Cleaned GitHub code dataset for LLM pretraining
- Suitable for code generation, code understanding, tool-use reasoning
- Filtered for permissive licenses and higher quality code
- Less noisy than raw GitHub dumps

**Risks:**
- Strong bias toward Python
- Limited language diversity compared to larger code corpora
- Smaller scale than starcoderdata
- May not fully cover real-world multi-language coding scenarios

**Approved for production:** Yes (recommended as a clean and lightweight code dataset)

---

## Wikipedia (English)

- **name:** wikipedia
- **provider:** Wikimedia
- **URL:** https://huggingface.co/datasets/wikimedia/wikipedia
- **License:** CC-BY-SA 3.0
- **Domain type:** Korean (Encyclopedia)
- **Expected language:** Korean
- **Format:** parquet

**Expected usefulness:**
- High-quality, well-structured encyclopedia corpus
- Provides factual and reliable knowledge
- Strong grammatical consistency and formal writing style
- Essential backbone dataset for Korean language modeling

**Risks:**
- Limited conversational or informal language
- Domain bias toward encyclopedic and formal tone
- Smaller scale compared to large web corpora
- May overlap with other web-based datasets

**Usage strategy:** Use as a core high-quality dataset; recommended contribution 10–20% of Korean domain.

**Approved for production:** Yes

---

## FineWeb

- **name:** fineweb
- **provider:** HuggingFaceFW
- **URL:** https://huggingface.co/datasets/HuggingFaceFW/fineweb
- **License:** ODC-By
- **Domain type:** English (Web Text)
- **Expected language:** English

**Expected usefulness:**
- Large-scale high-quality web corpus curated for LLM pretraining
- Provides diverse and natural internet text distribution
- Strong baseline dataset for general language modeling
- Balanced mix of domains and writing styles
- Higher quality compared to raw web datasets

**Risks:**
- Still contains noise typical of web data
- Possible duplication with other web datasets (e.g., RefinedWeb, OpenWebText)
- Requires deduplication and filtering
- May include biased or unsafe content

**Usage strategy:** Primary backbone dataset for English domain; recommended contribution 30–50% of English domain.

**Approved for production:** Yes

---

## FineWeb-Edu

- **name:** fineweb_edu
- **provider:** HuggingFaceFW
- **URL:** https://huggingface.co/datasets/HuggingFaceFW/fineweb-edu
- **License:** ODC-By
- **Domain type:** English (Educational Web Text)
- **Expected language:** English

**Expected usefulness:**
- High-quality educational subset of FineWeb
- Filtered for educational value — improves factual and instructional language

**Risks:**
- Smaller scale than full FineWeb
- May have domain bias toward educational content

**Usage strategy:** Combine with FineWeb for quality balance.

**Approved for production:** Yes

---

## Gutenberg

- **name:** gutenberg
- **provider:** sedthh
- **URL:** https://huggingface.co/datasets/sedthh/gutenberg_english
- **License:** Public Domain (Project Gutenberg)
- **Domain type:** English (Books / Literature)
- **Expected language:** English
- **Raw size:** ~tens of GB (estimated)
- **Format:** text

**Expected usefulness:**
- Large-scale collection of public domain books for LLM pretraining
- High-quality long-form text suitable for narrative understanding, long-context modeling, grammar and syntax stabilization
- Provides structured and coherent writing compared to web corpora

**Risks:**
- Domain bias toward literature and classical writing styles
- Language may be outdated or archaic
- Limited coverage of conversational or real-world web text
- Potential duplication with other book-based corpora

**Approved for production:** Yes (high-quality corpus; recommended as a supplementary dataset rather than a primary web-scale source)

---

## HPLT Korean

- **name:** hplt_korean (HPLT2.0_cleaned)
- **provider:** HPLT
- **URL:** https://huggingface.co/datasets/HPLT/HPLT2.0_cleaned
- **License:** CC0-1.0
- **Domain type:** Korean (Web Text)
- **Expected language:** Korean
- **Raw size:** ~tens of GB (≈39.8M documents)
- **Format:** parquet

**Expected usefulness:**
- Large-scale cleaned web corpus for multilingual pretraining
- Suitable for general Korean language modeling, web-style text distribution learning, large-scale token expansion
- Provides relatively cleaner data compared to raw Common Crawl

**Risks:**
- Still contains web noise despite cleaning
- Possible duplication with other web datasets (OSCAR, CulturaX)
- Quality variance across documents
- Limited structure compared to curated datasets (Wikipedia, AIHub)

**Approved for production:** Yes (recommended as a medium-scale web corpus; requires deduplication with other web datasets)

---

## CulturaX Korean

- **name:** culturax_ko
- **provider:** uonlp
- **URL:** https://huggingface.co/datasets/uonlp/CulturaX
- **License:** Mixed (based on mC4 / OSCAR / Common Crawl sources)
- **Domain type:** Korean (Web Text / Multilingual)
- **Expected language:** Korean
- **Raw size:** Extremely large (subset of multi-terabyte corpus)
- **Format:** parquet (streaming recommended)

**Expected usefulness:**
- Massive multilingual web corpus aggregated from mC4, OSCAR, Common Crawl variants
- Suitable for large-scale Korean token expansion, general web language modeling, improving robustness and coverage

**Risks:**
- High duplication risk with existing datasets (OSCAR, WebText, HPLT)
- Mixed quality due to heterogeneous sources
- Contains typical web noise (spam, boilerplate, low-quality text)
- Licensing complexity (derived from multiple sources)
- Requires strong filtering and cross-dataset deduplication

**Approved for production:** Yes, with conditions — must apply strong filtering and cross-deduplication; recommended as a large-scale expansion dataset rather than a primary high-quality corpus.

---

## 모두의 말뭉치 (AIHub Modu Corpus)

- **name:** aihub_modu
- **provider:** AIHub
- **URL:** https://aihub.or.kr/aihubdata/data/view.do?dataSetSn=624
- **License:** AIHub Terms of Use
- **Domain type:** Korean (General / Web Corpus)
- **Expected language:** Korean
- **Size:** ~8.95 GB

**Expected usefulness:**
- Large-scale Korean corpus covering diverse real-world language usage
- Provides balanced mixture of formal and informal text
- Suitable for general Korean language modeling
- High-quality dataset curated by AIHub
- Broad domain coverage; strong complement to web and encyclopedia datasets

**Risks:**
- Requires preprocessing due to nested JSON structure
- Potential duplication across samples
- License requires compliance with AIHub terms

**Usage strategy:** Core dataset for Korean domain; recommended contribution 15–25%.

**Approved for production:** Yes

---

## 대규모 구매도서 기반 한국어 말뭉치 (AIHub Books)

- **name:** aihub_books
- **provider:** AIHub
- **URL:** https://aihub.or.kr/aihubdata/data/view.do?dataSetSn=653
- **License:** AIHub Terms of Use
- **Domain type:** Korean (Books / Formal Text)
- **Expected language:** Korean
- **Size:** ~18.10 GB

**Expected usefulness:**
- High-quality long-form Korean text derived from books
- Suitable for long-context learning
- Improves structured and formal language understanding
- Long and coherent document structure, low noise, strong for knowledge acquisition

**Risks:**
- Strong bias toward formal/literary style
- Limited conversational diversity
- License requires compliance with AIHub terms

**Usage strategy:** High-quality backbone dataset; recommended contribution 10–20%.

**Approved for production:** Yes

---

## 온라인 구어체 말뭉치 (AIHub Online Colloquial)

- **name:** aihub_online_colloquial
- **provider:** AIHub
- **URL:** https://aihub.or.kr/aihubdata/data/view.do?dataSetSn=625
- **License:** AIHub Terms of Use
- **Domain type:** Korean (Conversational / SNS)
- **Expected language:** Korean
- **Size:** ~1.59 GB

**Expected usefulness:**
- Provides real-world conversational Korean
- Covers SNS and informal communication patterns
- Essential for improving dialogue and fluency
- Improves chat and instruction-following ability
- Reduces overly formal model outputs

**Risks:**
- Small dataset size
- Noisy text typical of SNS
- License requires compliance with AIHub terms

**Usage strategy:** Supplementary dataset; recommended contribution 5–10%.

**Approved for production:** Yes
