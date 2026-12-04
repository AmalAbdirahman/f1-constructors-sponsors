# ARCHIVED (Stage 0). Do not rerun: data/ref/sponsors.csv is now the hand-maintained
# source of truth and this script would regenerate the original undated draft.
# Kept only as a record of where the draft universe came from.
"""Draft sponsor universe from the user's pasted list (undated, unsourced).

Each row: team | source tier label | normalised tier | sponsor as written |
status | issuer | primary ticker | note

status: listed / private / owner (R3, Manufacturers' Cup) / series (F1-level
supplier, excluded) / state (government body, not investable) / check (unsure,
verify before use).
Tickers are from memory and MUST be verified (yfinance lookup) before use.
"""
import pandas as pd

RAW = """
Alpine|Title|title|BWT|check|BWT AG||believed delisted ~2023 (taken private); verify
Alpine|Premium|top|Eni|listed|Eni|ENI.MI|
Alpine|Premium|top|MSC Cruises|private|MSC Group||
Alpine|Premium|top|H. Moser & Cie.|private|MELB Holding||
Alpine|Premium|top|R5 TURBO 3E|owner|Renault|RNO.PA|Renault product = owner (R3)
Alpine|Premium|top|Adobe|listed|Adobe|ADBE|
Alpine|Team|other|Mobilize Financial Services|owner|Renault|RNO.PA|Renault subsidiary = owner (R3)
Alpine|Team|other|Qatar Airways|state|Qatar Airways||
Alpine|Team|other|Boeing|listed|Boeing|BA|
Alpine|Team|other|AtkinsRéalis|listed|AtkinsRéalis|ATRL.TO|
Alpine|Team|other|Cato Networks|private|||
Alpine|Team|other|Arctic Wolf|private|||
Alpine|Team|other|Avature|private|||
Alpine|Team|other|Businessolver|private|||
Alpine|Team|other|eToro|listed|eToro|ETOR|IPO May 2025; listed before freeze
Alpine|Team|other|The Venetian Resort|private|Apollo-owned operator||
Alpine|Team|other|viagogo|check|StubHub Holdings|STUB|parent IPO Sept 2025; confirm
Alpine|Team|other|Mercado Libre|listed|MercadoLibre|MELI|
Alpine|Team|other|Castore|private|||
Alpine|Team|other|New Era|private|||
Alpine|Team|other|OAKBERRY|private|||
Alpine|Team|other|Shamir|check|EssilorLuxottica|EL.PA|confirm ownership
Alpine|Team|other|Valvoline|check|Aramco?|2222.SR|F1 Valvoline brand = Valvoline Global (Aramco since 2023), NOT VVV; verify
Alpine|Team|other|Eurodatacar|check|||
Alpine|Team|other|IndraMind|check|Indra Sistemas?|IDR.MC|verify brand owner
Alpine|Team|other|MODO (Modo Casino)|private|||
Alpine|Team|other|Skip|check|||identity unclear
Alpine|Supplier/Licensee|supplier|3D Systems|listed|3D Systems|DDD|
Alpine|Supplier/Licensee|supplier|Alpinestars|private|||
Alpine|Supplier/Licensee|supplier|Beforeyouspeak Coffee|private|||
Alpine|Supplier/Licensee|supplier|Built For Athletes|private|||
Alpine|Supplier/Licensee|supplier|JAAQ|private|||
Alpine|Supplier/Licensee|supplier|Delphi|check|PHINIA?|PHIN|Delphi aftermarket brand went to PHINIA; verify
Alpine|Supplier/Licensee|supplier|D3O|check|||
Alpine|Supplier/Licensee|supplier|HMN24|check|||
Alpine|Supplier/Licensee|supplier|Matrix|check|||
Alpine|Supplier/Licensee|supplier|LUMI|check|||
Alpine|Supplier/Licensee|supplier|M-Experiment|check|||
Alpine|Supplier/Licensee|supplier|MISSION|check|||
Alpine|Supplier/Licensee|supplier|Pirelli|series|Pirelli|PIRC.MI|F1 control-tyre supplier: on every team
Alpine|Supplier/Licensee|supplier|Roland DG|private|||taken private 2024 (MBO)
Alpine|Supplier/Licensee|supplier|Trak Racer|private|||
Alpine|Supplier/Licensee|supplier|United Machining|private|||
Alpine|Supplier/Licensee|supplier|Endstate|private|||
Alpine|Supplier/Licensee|supplier|The James Brand|private|||
Alpine|Supplier/Licensee|supplier|Perfect Moment|check|Perfect Moment|PMNT|small-cap; verify listing
Aston Martin|Title|title|Aramco|listed|Saudi Aramco|2222.SR|Tadawul trades Sun-Thu; also F1 global partner
Aston Martin|Works PU|owner_pu|Honda|owner|Honda Motor|7267.T|PU partner (R3)
Aston Martin|Principal|top|Ma'aden|listed|Saudi Arabian Mining Co|1211.SR|
Aston Martin|Principal|top|Cognizant|listed|Cognizant|CTSH|
Aston Martin|Principal|top|NetApp|listed|NetApp|NTAP|
Aston Martin|Official/Associate/Technical|other|JCB|private|||
Aston Martin|Official/Associate/Technical|other|Hugo Boss (BOSS)|listed|Hugo Boss|BOSS.DE|
Aston Martin|Official/Associate/Technical|other|CoreWeave|listed|CoreWeave|CRWV|
Aston Martin|Official/Associate/Technical|other|Cognition|private|||
Aston Martin|Official/Associate/Technical|other|TikTok|private|ByteDance||
Aston Martin|Official/Associate/Technical|other|Ogio|check|||verify current owner
Aston Martin|Official/Associate/Technical|other|Oakley|listed|EssilorLuxottica|EL.PA|
Aston Martin|Official/Associate/Technical|other|Velocity Black|listed|Capital One|COF|acquired by Capital One 2023
Aston Martin|Official/Associate/Technical|other|Valvoline|check|Aramco?|2222.SR|see Alpine note; would duplicate title partner
Aston Martin|Official/Associate/Technical|other|NexGen|check|NexGen Energy?|NXE|verify which NexGen
Aston Martin|Official/Associate/Technical|other|ServiceNow|listed|ServiceNow|NOW|
Aston Martin|Official/Associate/Technical|other|Regent Seven Seas Cruises|listed|Norwegian Cruise Line Holdings|NCLH|
Aston Martin|Official/Associate/Technical|other|Financial Times|private|Nikkei||
Aston Martin|Official/Associate/Technical|other|Glenfiddich|private|William Grant & Sons||
Aston Martin|Official/Associate/Technical|other|Coinbase|listed|Coinbase|COIN|
Aston Martin|Official/Associate/Technical|other|Pepperstone|private|||
Aston Martin|Official/Associate/Technical|other|Circle|listed|Circle Internet Group|CRCL|IPO June 2025
Aston Martin|Official/Associate/Technical|other|Xerox|listed|Xerox|XRX|
Aston Martin|Official/Associate/Technical|other|Arm|listed|Arm Holdings|ARM|
Aston Martin|Official/Associate/Technical|other|Atlas Air|private|||taken private 2023
Aston Martin|Official/Associate/Technical|other|Elemis London|private|L'Occitane (taken private 2024)||
Aston Martin|Official/Associate/Technical|other|Public|private|||
Aston Martin|Official/Associate/Technical|other|Morrison Foerster|private|||law firm
Aston Martin|Official/Associate/Technical|other|KROWN|check|||
Aston Martin|Official/Associate/Technical|other|Puma|listed|Puma|PUM.DE|
Aston Martin|Official/Associate/Technical|other|UKG|private|||
Aston Martin|Official/Associate/Technical|other|BK8 News|private|||
Aston Martin|Official/Associate/Technical|other|Pirelli|series|Pirelli|PIRC.MI|
Audi|Works/Title|owner_pu|Audi|owner|Volkswagen AG|VOW3.DE|team owner; brand in team name is not a sponsor (R3)
Audi|Title|title|Revolut|private|||
Audi|Official/Supplier|other|bp / Castrol|listed|BP|BP.L|
Audi|Official/Supplier|other|adidas|listed|adidas|ADS.DE|
Audi|Official/Supplier|other|Visit Qatar|state|||
Audi|Official/Supplier|other|Gillette (Braun, Venus)|listed|Procter & Gamble|PG|
Audi|Official/Supplier|other|Libertex|private|||
Audi|Official/Supplier|other|Piquadro|check|Piquadro|PQ.MI|small-cap Milan; verify
Audi|Official/Supplier|other|Paulaner|private|||
Audi|Official/Supplier|other|Extreme Networks|listed|Extreme Networks|EXTR|
Audi|Official/Supplier|other|Nexo|private|||
Audi|Official/Supplier|other|NinjaOne|private|||
Audi|Official/Supplier|other|World of Hyatt|listed|Hyatt|H|
Audi|Official/Supplier|other|Perk|private|||
Audi|Official/Supplier|other|ic! berlin|private|||
Audi|Official/Supplier|other|ElevenLabs|private|||
Audi|Official/Supplier|other|Aleph|check|||
Audi|Official/Supplier|other|Camozzi|private|||
Audi|Official/Supplier|other|Sabelt|private|||
Audi|Official/Supplier|other|JigSpace|private|||
Audi|Official/Supplier|other|Specialized|private|||
Audi|Official/Supplier|other|Bell Helmets|check|||ownership changed 2025; verify
Audi|Official/Supplier|other|Mammoet|private|SHV||
Audi|Official/Supplier|other|Glasurit|check|BASF|BAS.DE|BASF coatings sale to Carlyle: check timing (R7)
Audi|Official/Supplier|other|Öhlins|private|Tenneco||
Audi|Official/Supplier|other|Pirelli|series|Pirelli|PIRC.MI|
Cadillac|Owner|owner_pu|General Motors|owner|General Motors|GM|owner (R3)
Cadillac|Owner|owner_pu|TWG Motorsports|owner|TWG Global||private co-owner
Cadillac|Official/Technical|other|TWG AI|owner|TWG Global||owner affiliate (R3)
Cadillac|Official/Technical|other|Frontieras North America|private|||
Cadillac|Official/Technical|other|3M|listed|3M|MMM|
Cadillac|Official/Technical|other|Claro|listed|América Móvil|AMXB.MX|
Cadillac|Official/Technical|other|Core Scientific|check|Core Scientific|CORZ|CoreWeave deal status; verify
Cadillac|Official/Technical|other|IFS|private|||
Cadillac|Official/Technical|other|Jim Beam|private|Suntory Holdings||listed Suntory Beverage is sideways: excluded (R4)
Cadillac|Official/Technical|other|Tenneco|private|||
Cadillac|Official/Technical|other|Tommy Hilfiger|listed|PVH|PVH|
Cadillac|Official/Technical|other|Alpinestars|private|||
Cadillac|Official/Technical|other|Pirelli|series|Pirelli|PIRC.MI|
Ferrari|Owner|owner_pu|Ferrari N.V.|owner|Ferrari N.V.|RACE.MI|team itself (R3); not in your list
Ferrari|Title|title|HP|listed|HP Inc.|HPQ|NOT Hewlett Packard Enterprise (Mercedes)
Ferrari|Premium|top|Shell|listed|Shell|SHEL.L|
Ferrari|Premium|top|UniCredit|listed|UniCredit|UCG.MI|
Ferrari|Premium|top|IBM|listed|IBM|IBM|
Ferrari|Premium|top|CEVA Logistics|private|CMA CGM||
Ferrari|Premium|top|Puma|listed|Puma|PUM.DE|
Ferrari|Premium|top|ZYN|listed|Philip Morris International|PM|brand owner via Swedish Match
Ferrari|Team/Official|other|Ambipar|check|Ambipar|AMBP3.SA|2025 financial distress; verify
Ferrari|Team/Official|other|BingX|private|||
Ferrari|Team/Official|other|Peroni Nastro Azzurro 0.0%|listed|Asahi Group|2502.T|
Ferrari|Team/Official|other|Richard Mille|private|||
Ferrari|Team/Official|other|Bitdefender|private|||
Ferrari|Team/Official|other|DXC Technology|listed|DXC|DXC|
Ferrari|Team/Official|other|Genesys|private|||
Ferrari|Team/Official|other|ZCG|private|||
Ferrari|Team/Official|other|Vantage|private|||
Ferrari|Team/Official|other|Aon|listed|Aon|AON|
Ferrari|Team/Official|other|Ray-Ban|listed|EssilorLuxottica|EL.PA|
Ferrari|Team/Official|other|Chivas Regal|listed|Pernod Ricard|RI.PA|
Ferrari|Team/Official|other|G.H. Mumm|check|Pernod Ricard|RI.PA|confirm still Pernod-owned; same issuer as Chivas (R5)
Ferrari|Team/Official|other|Espacio|check|||
Ferrari|Team/Official|other|VistaJet|private|||
Ferrari|Team/Official|other|Marina Bay Sands|listed|Las Vegas Sands|LVS|
Ferrari|Team/Official|other|SkinCeuticals|listed|L'Oréal|OR.PA|
Ferrari|Team/Official|other|WHOOP|private|||
Ferrari|Team/Official|other|Technogym|listed|Technogym|TGYM.MI|
Ferrari|Team/Official|other|IVECO|check|Iveco Group|IVG.MI|Tata takeover: check completion date (R7)
Ferrari|Team/Official|other|Ecopol|check|||
Ferrari|Team/Official|other|PUBG Mobile|check|Krafton?|259960.KS|publisher differs by region; verify
Ferrari|Team/Official|other|S.Pellegrino|listed|Nestlé|NESN.SW|
Ferrari|Technical|supplier|Pirelli|series|Pirelli|PIRC.MI|
Ferrari|Technical|supplier|Brembo|listed|Brembo|BRE.MI|
Ferrari|Technical|supplier|SKF|listed|SKF|SKF-B.ST|
Ferrari|Technical|supplier|Garrett|listed|Garrett Motion|GTX|
Ferrari|Technical|supplier|Öhlins|private|Tenneco||
Ferrari|Technical|supplier|NGK|listed|Niterra|5334.T|
Ferrari|Technical|supplier|Riedel|private|||
Ferrari|Technical|supplier|Bell|check|||
Ferrari|Technical|supplier|Sabelt|private|||
Ferrari|Technical|supplier|BBS|check|||
Haas|Title|title|TOYOTA GAZOO Racing (TGR)|listed|Toyota Motor|7203.T|carmaker named as title partner, not owner: counts
Haas|Principal/Official/Technical (merged)|other|Haas Automation|owner|Gene Haas||owner's company (R3), private
Haas|Principal/Official/Technical (merged)|other|Haas Tooling|owner|Gene Haas||owner's company (R3), private
Haas|Principal/Official/Technical (merged)|other|MoneyGram|private|||taken private 2023
Haas|Principal/Official/Technical (merged)|other|Bradesco|listed|Banco Bradesco|BBDC4.SA|share class: pick most liquid (R5)
Haas|Principal/Official/Technical (merged)|other|Play'n GO|private|||
Haas|Principal/Official/Technical (merged)|other|IC|check|||
Haas|Principal/Official/Technical (merged)|other|Alpinestars|private|||
Haas|Principal/Official/Technical (merged)|other|Castore|private|||
Haas|Principal/Official/Technical (merged)|other|New Era|private|||
Haas|Principal/Official/Technical (merged)|other|TravisMathew|check|Topgolf Callaway / Callaway|MODG|verify ticker after 2025 restructure
Haas|Principal/Official/Technical (merged)|other|Tricorp Workwear|private|||
Haas|Principal/Official/Technical (merged)|other|Schuberth|private|||
Haas|Principal/Official/Technical (merged)|other|Taittinger|private|||
Haas|Principal/Official/Technical (merged)|other|MGM Rewards|listed|MGM Resorts|MGM|
Haas|Principal/Official/Technical (merged)|other|CommScope|listed|CommScope|COMM|large 2025 divestment: check adjusted prices
Haas|Principal/Official/Technical (merged)|other|Mphasis|listed|Mphasis|MPHASIS.NS|
Haas|Principal/Official/Technical (merged)|other|Orion180|private|||
Haas|Principal/Official/Technical (merged)|other|Ruckus|check|CommScope?|COMM|duplicate issuer if still CommScope (R5)
Haas|Principal/Official/Technical (merged)|other|UChicago Medicine|private|||non-profit
Haas|Principal/Official/Technical (merged)|other|Infobip|private|||
Haas|Principal/Official/Technical (merged)|other|Vellamo Water|private|||
Haas|Principal/Official/Technical (merged)|other|Zoomex|private|||
Haas|Principal/Official/Technical (merged)|other|Fix Network|check|||
Haas|Principal/Official/Technical (merged)|other|Singha|private|Boon Rawd||
Haas|Principal/Official/Technical (merged)|other|Pirelli|series|Pirelli|PIRC.MI|
McLaren|Title|title|Mastercard|listed|Mastercard|MA|
McLaren|Principal & Major|top|OKX|private|||
McLaren|Principal & Major|top|Google|listed|Alphabet|GOOGL|one class only (R5)
McLaren|Principal & Major|top|British American Tobacco|listed|BAT|BATS.L|
McLaren|Principal & Major|top|DP World|private|Dubai govt||
McLaren|Principal & Major|top|Cisco|listed|Cisco|CSCO|
McLaren|Principal & Major|top|Dell Technologies|listed|Dell|DELL|
McLaren|Principal & Major|top|Goldman Sachs|listed|Goldman Sachs|GS|
McLaren|Official/Technical|other|Allwyn|check|Allwyn / OPAP|OPAP.AT|Allwyn-OPAP combination; verify
McLaren|Official/Technical|other|Etihad Airways|state|||
McLaren|Official/Technical|other|Puma|listed|Puma|PUM.DE|
McLaren|Official/Technical|other|Reiss|private|||
McLaren|Official/Technical|other|Monster Energy|listed|Monster Beverage|MNST|
McLaren|Official/Technical|other|Jack Daniel's|listed|Brown-Forman|BF-B|
McLaren|Official/Technical|other|Hilton|listed|Hilton|HLT|
McLaren|Official/Technical|other|TUMI|listed|Samsonite|1910.HK|check for listing change
McLaren|Official/Technical|other|Richard Mille|private|||
McLaren|Official/Technical|other|FxPro|private|||
McLaren|Official/Technical|other|Deloitte|private|||
McLaren|Official/Technical|other|CNBC|check|Versant / Comcast|VSNT|Comcast cable spin-off (Versant): check date and which issuer at freeze
McLaren|Official/Technical|other|Ashurst|private|||
McLaren|Official/Technical|other|KAUST|state|||university
McLaren|Official/Technical|other|Splunk|listed|Cisco|CSCO|duplicate issuer (R5)
McLaren|Official/Technical|other|Alteryx|private|||taken private 2024
McLaren|Official/Technical|other|Smartsheet|private|||taken private 2025
McLaren|Official/Technical|other|Medallia|private|||
McLaren|Official/Technical|other|Arrow Electronics|listed|Arrow Electronics|ARW|
McLaren|Official/Technical|other|AkzoNobel-Sikkens|check|AkzoNobel|AKZA.AS|Axalta merger: check status (R7)
McLaren|Official/Technical|other|DeWalt|listed|Stanley Black & Decker|SWK|
McLaren|Official/Technical|other|Okta|listed|Okta|OKTA|
McLaren|Official/Technical|other|Greene Tweed|private|||
McLaren|Official/Technical|other|T-Mobile|listed|T-Mobile US|TMUS|
McLaren|Official/Technical|other|LEGO|private|||
McLaren|Official/Technical|other|Iron Mountain|listed|Iron Mountain|IRM|
McLaren|Official/Technical|other|Workday|listed|Workday|WDAY|
McLaren|Official/Technical|other|Groq|private|||
McLaren|Official/Technical|other|Rubrik|listed|Rubrik|RBRK|
McLaren|Official/Technical|other|Ecolab|listed|Ecolab|ECL|
McLaren|Official/Technical|other|Schneider Electric|listed|Schneider Electric|SU.PA|
McLaren|Official/Technical|other|Pirelli|series|Pirelli|PIRC.MI|
Mercedes|Owner|owner_pu|Mercedes-Benz Group|owner|Mercedes-Benz Group|MBG.DE|1/3 owner (R3); not in your list
Mercedes|Title|title|PETRONAS|state|Petronas||state-owned; listed subsidiaries excluded (R4)
Mercedes|Principal|top|INEOS|owner|INEOS||1/3 team owner (R3), private
Mercedes|Principal|top|CrowdStrike|listed|CrowdStrike|CRWD|
Mercedes|Principal|top|Microsoft|listed|Microsoft|MSFT|
Mercedes|Team/Technical|other|adidas|listed|adidas|ADS.DE|
Mercedes|Team/Technical|other|TeamViewer|listed|TeamViewer|TMV.DE|
Mercedes|Team/Technical|other|UBS|listed|UBS|UBSG.SW|
Mercedes|Team/Technical|other|Qualcomm Snapdragon|listed|Qualcomm|QCOM|
Mercedes|Team/Technical|other|G42|private|||
Mercedes|Team/Technical|other|Akkodis|listed|Adecco|ADEN.SW|
Mercedes|Team/Technical|other|IWC Schaffhausen|listed|Richemont|CFR.SW|
Mercedes|Team/Technical|other|Hewlett Packard Enterprise|listed|HPE|HPE|NOT HP Inc. (Ferrari)
Mercedes|Team/Technical|other|Solera|private|||
Mercedes|Team/Technical|other|Einhell|listed|Einhell|EIN3.DE|
Mercedes|Team/Technical|other|AMD|listed|AMD|AMD|
Mercedes|Team/Technical|other|Sherwin-Williams|listed|Sherwin-Williams|SHW|
Mercedes|Team/Technical|other|Endless|private|||
Mercedes|Team/Technical|other|SAP|listed|SAP|SAP.DE|
Mercedes|Team/Technical|other|WhatsApp|listed|Meta Platforms|META|
Mercedes|Team/Technical|other|Meta AI|listed|Meta Platforms|META|duplicate issuer (R5)
Mercedes|Team/Technical|other|BetterUp|private|||
Mercedes|Team/Technical|other|Signify|listed|Signify|LIGHT.AS|
Mercedes|Team/Technical|other|Mous|private|||
Mercedes|Team/Technical|other|Nasdaq|listed|Nasdaq Inc.|NDAQ|
Mercedes|Team/Technical|other|Marriott Bonvoy|listed|Marriott|MAR|
Mercedes|Team/Technical|other|PepsiCo|listed|PepsiCo|PEP|
Mercedes|Team/Technical|other|Nu|listed|Nu Holdings|NU|
Mercedes|Team/Technical|other|Pirelli|series|Pirelli|PIRC.MI|
Red Bull|Owner|owner_pu|Red Bull GmbH|owner|Red Bull GmbH||private owner
Red Bull|Title|title|Oracle|listed|Oracle|ORCL|
Red Bull|PU|owner_pu|Ford|owner|Ford Motor|F|PU partner (R3)
Red Bull|Official/Technical|other|TAG Heuer|listed|LVMH|MC.PA|LVMH is also F1 global partner
Red Bull|Official/Technical|other|Visa|listed|Visa|V|also Racing Bulls title
Red Bull|Official/Technical|other|Mobil 1|listed|ExxonMobil|XOM|
Red Bull|Official/Technical|other|Esso|listed|ExxonMobil|XOM|duplicate issuer (R5)
Red Bull|Official/Technical|other|Rauch|private|||
Red Bull|Official/Technical|other|Heineken|listed|Heineken N.V.|HEIA.AS|also F1 global partner
Red Bull|Official/Technical|other|Siemens|listed|Siemens|SIE.DE|
Red Bull|Official/Technical|other|AT&T|listed|AT&T|T|
Red Bull|Official/Technical|other|Hexagon|listed|Hexagon|HEXA-B.ST|
Red Bull|Official/Technical|other|DMG Mori|listed|DMG Mori|6141.T|
Red Bull|Official/Technical|other|Ansys|listed|Synopsys|SNPS|Ansys acquired by Synopsys July 2025
Red Bull|Official/Technical|other|PWR|listed|PWR Holdings|PWH.AX|
Red Bull|Official/Technical|other|Armor All|listed|Energizer|ENR|
Red Bull|Official/Technical|other|Castore|private|||
Red Bull|Official/Technical|other|New Era|private|||
Red Bull|Official/Technical|other|Hard Rock International|private|||
Red Bull|Official/Technical|other|Rokt|private|||
Red Bull|Official/Technical|other|Sparco|private|||
Red Bull|Official/Technical|other|Gate.io|private|||
Red Bull|Official/Technical|other|1Password|private|||
Red Bull|Official/Technical|other|YETI|listed|YETI|YETI|
Red Bull|Official/Technical|other|Maui Jim|listed|Kering|KER.PA|
Red Bull|Official/Technical|other|AvaTrade|private|||
Red Bull|Official/Technical|other|Pepe Jeans|private|||
Red Bull|Official/Technical|other|Philips|listed|Philips|PHIA.AS|
Red Bull|Official/Technical|other|Neat|private|||
Red Bull|Official/Technical|other|mophie|private|ZAGG||
Red Bull|Official/Technical|other|Athletic Propulsion Labs|private|||
Red Bull|Official/Technical|other|Carlyle|listed|Carlyle Group|CG|
Red Bull|Official/Technical|other|DAMAC Properties|private|||delisted 2021
Red Bull|Official/Technical|other|Clear (Unilever)|listed|Unilever|ULVR.L|
Red Bull|Official/Technical|other|Indeed|listed|Recruit Holdings|6098.T|
Red Bull|Official/Technical|other|Pirelli|series|Pirelli|PIRC.MI|
Racing Bulls|Owner|owner_pu|Red Bull GmbH|owner|Red Bull GmbH||private owner
Racing Bulls|Title|title|Visa|listed|Visa|V|co-title: split title weight (R4)
Racing Bulls|Title|title|Cash App|listed|Block|XYZ|ticker changed SQ->XYZ Jan 2025
Racing Bulls|PU|owner_pu|Ford|owner|Ford Motor|F|PU partner (R3)
Racing Bulls|Official/Technical|other|Hugo|listed|Hugo Boss|BOSS.DE|
Racing Bulls|Official/Technical|other|Hugo Eyewear|check|Safilo?|SFL.MI|licensee vs brand owner; or merge with Hugo Boss
Racing Bulls|Official/Technical|other|Tudor|private|Rolex||
Racing Bulls|Official/Technical|other|Mobil 1|listed|ExxonMobil|XOM|
Racing Bulls|Official/Technical|other|Randstad|listed|Randstad|RAND.AS|
Racing Bulls|Official/Technical|other|Siemens|listed|Siemens|SIE.DE|
Racing Bulls|Official/Technical|other|XMTrading|private|||
Racing Bulls|Official/Technical|other|NEFT Vodka|private|||
Racing Bulls|Official/Technical|other|Piquadro|check|Piquadro|PQ.MI|
Racing Bulls|Official/Technical|other|RebelDot|private|||
Racing Bulls|Official/Technical|other|Airtasker|listed|Airtasker|ART.AX|
Racing Bulls|Official/Technical|other|Dynatrace|listed|Dynatrace|DT|
Racing Bulls|Official/Technical|other|Student.com|private|||
Racing Bulls|Official/Technical|other|Roboze|private|||
Racing Bulls|Official/Technical|other|Hahn Air|private|||
Racing Bulls|Official/Technical|other|Cefla|private|||
Racing Bulls|Official/Technical|other|Yugo|check|||
Racing Bulls|Official/Technical|other|Confluent|check|Confluent|CFLT|IBM cash takeover: check completion date (R7)
Racing Bulls|Official/Technical|other|Nouryon|private|||
Racing Bulls|Official/Technical|other|Riedel|private|||
Racing Bulls|Official/Technical|other|Pirelli|series|Pirelli|PIRC.MI|
Williams|Owner|owner_pu|Dorilton Ventures|owner|Dorilton Capital||owner listed as a partner (R3)
Williams|Title|title|Atlassian|listed|Atlassian|TEAM|
Williams|Official/Technical|other|Barclays|listed|Barclays|BARC.L|
Williams|Official/Technical|other|Anthropic (Claude)|private|||
Williams|Official/Technical|other|Komatsu|listed|Komatsu|6301.T|
Williams|Official/Technical|other|Kraken|check|||private at freeze? if it IPOs mid-season, exclude (R6)
Williams|Official/Technical|other|BNY|listed|BNY|BK|
Williams|Official/Technical|other|Gulf Oil|private|Gulf Oil International||listed Indian affiliate is sideways: excluded (R4)
Williams|Official/Technical|other|Duracell|listed|Berkshire Hathaway|BRK-B|
Williams|Official/Technical|other|Stephens|private|||
Williams|Official/Technical|other|SIA|check|||Singapore Airlines (C6L.SI)? verify
Williams|Official/Technical|other|VAST Data|private|||
Williams|Official/Technical|other|Keeper Security|private|||
Williams|Official/Technical|other|Zoox|listed|Amazon|AMZN|wholly owned subsidiary (R4)
Williams|Official/Technical|other|Betway|listed|Super Group|SGHC|
Williams|Official/Technical|other|Jackpot City Casino|private|||
Williams|Official/Technical|other|Airia|private|||
Williams|Official/Technical|other|Brillio|private|||
Williams|Official/Technical|other|NMC|check|||
Williams|Official/Technical|other|Wilkinson Sword|listed|Edgewell|EPC|
Williams|Official/Technical|other|Estrella Galicia 0,0|private|Hijos de Rivera||
Williams|Official/Technical|other|Nuveen|private|TIAA||
Williams|Official/Technical|other|New Era|private|||
Williams|Official/Technical|other|Girard-Perregaux|private|||Kering sold it 2024
Williams|Official/Technical|other|Sparco|private|||
Williams|Official/Technical|other|Pirelli|series|Pirelli|PIRC.MI|
"""

cols = ["team", "source_tier", "tier", "sponsor", "status", "issuer", "ticker", "note"]
rows = [l.split("|") for l in RAW.strip().splitlines()]
assert all(len(r) == 8 for r in rows), [r for r in rows if len(r) != 8]
df = pd.DataFrame(rows, columns=cols)
df.to_csv("sponsors_draft.csv", index=False)

# Summary: what each team's main index would look like under R1-R8
main = df[(df.status == "listed") & (df.tier != "owner_pu")]
summ = pd.DataFrame({
    "partners_in_list": df[df.tier != "owner_pu"].groupby("team").size(),
    "listed_issuers": main.groupby("team").ticker.nunique(),
    "title_listed": main[main.tier == "title"].groupby("team").ticker.nunique(),
    "top_tier_listed": main[main.tier == "top"].groupby("team").ticker.nunique(),
    "check": df[df.status == "check"].groupby("team").size(),
}).fillna(0).astype(int)
summ["has_top_tier_label"] = df.groupby("team").tier.apply(lambda s: (s == "top").any())
print(summ.sort_values("listed_issuers", ascending=False).to_string())
print("\nstatus counts:\n", df.status.value_counts().to_string())
multi = main.groupby("ticker").team.nunique()
print("\nissuers in >1 team:", main[main.ticker.isin(multi[multi > 1].index)]
      .groupby("ticker").team.apply(lambda s: sorted(set(s))).to_dict())
