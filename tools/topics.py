#!/usr/bin/env python3
"""Topic list and keyword rules for topic-by-topic study.

Usage:
  python3 tools/topics.py            write supabase/migrations/20261206_pastq_topics_rules.sql
  python3 tools/topics.py --check    only validate the rules (every pattern compiles, names are unique)

Each subject has an ORDERED list of (topic, terms). The order is the order students see the topics in AND the order the rules are tried:
the first topic whose terms match a question wins, so put narrow topics before broad ones. A question that matches nothing is
stored as 'Other'. Subjects that are not listed here have no topic list yet (the apps then show "All questions").

How terms are written (they become one Postgres regex per topic, matched case-insensitively):
  word       matches at the START of a word ("photosynth" matches photosynthesis)
  word$      whole word only ("base$" does not match "baseline")
  !regex     raw regex, used as written (for symbols, LaTeX, patterns that do not start at a word)
Postgres ARE syntax: \\m word start, \\M word end, \\y either. Never use \\b (it means backspace there).

After changing a rule: regenerate the SQL, apply it, then run   select pastq_assign_topics(true);
The assignment is keyword based, so it is a first pass: a person or a later AI pass can fix single questions with pastq_set_topics.
"""
import re, sys, os

R = {}  # subject -> [(topic, [terms])]

R["Mathematics"] = [
    ("Number bases", ["number base", "base (two|three|four|five|six|seven|eight|nine)$", "binary (number|digit|numeral|system)", "octal$", "!_\\{?(two|three|four|five|six|seven|eight|nine)\\}?"]),
    ("Logarithms", ["logarithm", "log$", "lg$", "!\\mlog\\(", "!\\mlog\\\\"]),
    ("Matrices and determinants", ["matri(x|ces)", "determinant"]),
    ("Sets and Venn diagrams", ["venn", "subset", "universal set", "intersection", "union$", "sets?$", "!\\\\cup", "!\\\\cap", "!∪", "!∩"]),
    ("Sequences and series", ["arithmetic progression", "geometric progression", "common difference", "common ratio", "sequence", "series$", "nth term", "sum to infinity", "!\\mG\\.?P\\.?\\M", "!\\mA\\.?P\\.?\\M"]),
    ("Permutation and combination", ["permutation", "combination", "arrange", "factorial", "nCr$", "nPr$", "!\\m[0-9n]!"]),
    ("Probability", ["probabilit", "dice$", "die$", "coin$", "at random", "chance"]),
    ("Statistics", ["mean$", "median", "mode$", "histogram", "pie chart", "bar chart", "frequency", "standard deviation", "variance", "cumulative", "class interval", "ogive", "data$", "average", "deviation"]),
    ("Vectors", ["vector", "resultant", "unit vector", "displacement", "magnitude", "!\\\\vec", "!\\\\overrightarrow"]),
    ("Calculus", ["differentiat", "integrat", "derivative", "stationary", "turning point", "maximum value", "minimum value", "gradient of the curve", "area under", "dy/dx", "!\\\\int", "!\\\\frac\\{d"]),
    ("Trigonometry", ["sin$", "cos$", "tan$", "cot$", "sec$", "cosec", "trigonometr", "bearing", "elevation", "depression", "sine rule", "cosine rule", "!\\\\theta", "!\\\\alpha"]),
    ("Coordinate geometry and graphs", ["gradient", "slope", "straight line", "equation of (a |the )?(line|circle)", "midpoint", "mid-point", "distance between", "coordinate", "intercept", "x-axis", "y-axis", "graph$", "locus", "loci$"]),
    ("Mensuration (area and volume)", ["area$", "perimeter", "circumference", "volume", "surface area", "sector$", "arc$", "cylinder", "cone$", "sphere", "cuboid", "prism", "pyramid", "frustum"]),
    ("Geometry (angles, triangles, circles)", ["angle", "triangle", "polygon", "parallelogram", "rhombus", "trapezi", "rectangle", "square$", "circle", "chord$", "tangent", "bisector", "congruent", "similar$", "diagram", "construct"]),
    ("Variation", ["varies", "variation", "proportional", "inversely", "directly"]),
    ("Modular arithmetic", ["modulo", "mod$", "clock arithmetic", "congruen"]),
    ("Binary operations", ["binary operation", "operation$", "defined by", "!\\\\oplus", "!\\\\ast", "!⊕"]),
    ("Indices and surds", ["surd", "rationali[sz]", "indices", "index$", "exponent", "!\\mP -?[0-9]"]),
    ("Functions and relations", ["function", "inverse", "domain", "mapping", "composite", "!\\mf\\(", "!\\mg\\("]),
    ("Inequalities", ["inequalit", "range of values", "greater than", "less than"]),
    ("Quadratic and simultaneous equations", ["quadratic", "roots? of", "simultaneous", "completing the square", "discriminant"]),
    ("Algebra (expressions and equations)", ["factori[sz]e", "factors?$", "simplify", "solve", "equation", "expand", "expression", "polynomial", "remainder", "make .* the subject", "subject of"]),
    ("Percentages, profit and interest", ["percent", "profit", "loss$", "interest", "discount", "commission", "depreciat", "vat$", "tax$", "cost price", "selling price", "bought", "sold$", "!%"]),
    ("Ratio, rate and proportion", ["ratio", "rate$", "shared", "speed", "km/h", "workers", "days$", "hours", "tank", "pipe"]),
    ("Fractions, decimals and approximation", ["fraction", "decimal", "significant figure", "standard form", "approximat", "correct to", "nearest", "recurring", "lcm", "hcf", "prime", "multiple", "integer", "divisible", "whole number"]),
]

R["English Language"] = [
    ("Cloze passages", ["passage below has gaps", "numbered gaps", "gaps? (indicate|following)", "!_{2}\\d+_{2}", "!\\.{3}\\d+\\.{3}"]),
    ("Antonyms (opposite meaning)", ["opposite in meaning", "antonym", "opposite$"]),
    ("Synonyms (nearest meaning)", ["nearest in meaning", "synonym", "same in meaning", "similar in meaning", "closest in meaning", "most nearly"]),
    ("Oral English (sounds and stress)", ["consonant sound", "vowel sound", "stress", "rhyme", "transcri", "phonetic", "diphthong", "pronunciation", "pronounc", "syllable", "oral$", "intonation", "monophthong", "same sound", "letters? underlined", "letter\\(s\\) underlined", "underlined (letter|part|syllable|sound)"]),
    ("Sentence interpretation", ["best explains the information", "information conveyed", "interpretation", "implie", "infer"]),
    ("Idioms and phrasal verbs", ["idiom", "phrasal verb", "proverb", "expression", "figure of speech", "simile", "metaphor", "personification", "hyperbole", "irony"]),
    ("Lexis and structure (gap filling)", ["best completes", "completes the gap", "completes the sentence", "gap$", "blank$", "most appropriate (option|word)", "!_{2,}", "!\\.{3,}"]),
    ("Summary, essay and letter writing", ["summar", "essay", "letter writing", "write a letter", "composition", "formal letter", "informal letter", "speech", "article"]),
    ("Comprehension passages", ["comprehension", "according to the (passage|author|writer)", "the (writer|author|poet)", "paragraph", "main idea", "tone$", "mood$", "!^([\\s\\S]{200}){3}"]),
    ("Grammar (concord, tenses, clauses)", ["concord", "tense", "subject.verb", "preposition", "conjunction", "pronoun", "adjective", "adverb", "noun", "verb", "clause", "phrase", "participle", "gerund", "infinitive", "passive", "reported", "direct speech", "question tag", "conditional", "modal", "article", "determiner", "punctuat", "apostrophe", "spelling", "relative"]),
]

R["Physics"] = [
    ("Measurement and units", ["unit$", "units$", "dimension", "significant", "vernier", "micrometer", "screw gauge", "SI$", "fundamental quantit", "derived quantit", "measur"]),
    ("Atomic and nuclear physics", ["radioactiv", "nucle", "half-life", "half life", "isotope", "alpha", "beta$", "gamma", "photoelectric", "photon", "quantum", "planck", "electron", "atom", "x-ray", "decay", "fission", "fusion", "bohr", "thermionic", "cathode", "work function", "de broglie", "uncertainty", "energy level", "emission", "spectral", "wave-particle"]),
    ("Electronics and semiconductors", ["semiconductor", "diode", "transistor", "logic gate", "AND gate", "OR gate", "NOT gate", "n-type", "p-type", "doping", "rectif"]),
    ("Magnetism and electromagnetism", ["magnet", "flux", "solenoid", "motor", "dynamo", "generator", "transformer", "inductance", "induced", "faraday", "lenz", "alternating", "a\\.c\\.", "d\\.c\\.", "reactance", "impedance", "coil", "armature", "!\\mfield (lines|due)"]),
    ("Electrostatics", ["electric field", "capacitor", "capacitance", "electrostatic", "coulomb", "electroscope", "dielectric", "point charge", "lightning", "charged (sphere|body|conductor|plate)", "charge$"]),
    ("Current electricity", ["current", "resistor", "resistance", "ohm", "circuit", "cell$", "battery", "voltmeter", "ammeter", "volt", "potential difference", "e\\.?m\\.?f", "internal resistance", "kilowatt", "fuse", "watt", "shunt", "multiplier", "rheostat", "potentiometer", "wheatstone", "electrical energy"]),
    ("Light and optics", ["light", "lens", "mirror", "reflect", "refract", "ray$", "rays$", "prism", "spectrum", "image", "focal", "magnif", "telescope", "microscope", "eclipse", "diffract", "interference", "polari", "colour", "rainbow", "eye$", "camera", "critical angle", "total internal", "pinhole"]),
    ("Waves and sound", ["wave", "sound", "echo", "resonan", "vibrat", "frequency", "wavelength", "string$", "pipe$", "harmonic", "overtone", "musical", "pitch", "doppler", "note$", "ultrasonic", "loud", "transverse", "longitudinal"]),
    ("Heat and thermal physics", ["heat", "temperature", "thermomet", "expansion", "specific heat", "latent", "gas law", "boyle", "charles", "kelvin", "calorimeter", "conduct(ion|or)", "convection", "radiation", "evaporation", "boiling", "melting", "vapour", "humidity", "ideal gas", "kinetic theory", "thermal"]),
    ("Pressure and fluids", ["pressure", "barometer", "manometer", "hydraulic", "density", "upthrust", "archimedes", "floating", "buoyan", "fluid", "liquid", "relative density", "surface tension", "viscosity", "capillar", "hydrometer"]),
    ("Work, energy, power and machines", ["work$", "energy", "power$", "machine", "mechanical advantage", "velocity ratio", "efficiency", "pulley", "lever", "inclined plane", "kinetic", "potential energy", "joule"]),
    ("Gravitation and simple harmonic motion", ["gravitation", "gravity", "kepler", "orbit", "satellite", "escape velocity", "simple harmonic", "pendulum", "oscillat", "spring$", "hooke", "elastic", "extension"]),
    ("Motion (speed, velocity, acceleration)", ["velocity", "accelerat", "speed", "displacement", "projectile", "free fall", "falling", "uniform motion", "distance-time", "retard", "journey", "trajectory"]),
    ("Forces, momentum and equilibrium", ["newton", "momentum", "impulse", "force", "friction", "equilibrium", "moment$", "moments$", "torque", "resultant", "couple$", "centre of gravity", "center of gravity", "inertia", "centripetal", "circular motion", "angular", "scalar", "vector", "weight$", "mass$"]),
]

R["Chemistry"] = [
    ("Introduction, laboratory work and chemical change", ["chemical change", "physical change", "hypothesis", "scientific method", "laboratory apparatus", "branch of science", "bunsen", "kipp", "apparatus"]),
    ("Separation of mixtures and purification", ["separat", "filtrat", "distillat", "chromatograph", "crystalli", "sublimat", "decant", "centrifug", "purif", "mixture"]),
    ("Gas laws and kinetic theory", ["boyle", "charles", "gay-lussac", "ideal gas", "kinetic theory", "graham", "diffusion", "partial pressure", "combined gas", "absolute zero"]),
    ("Energy changes (thermochemistry)", ["enthalpy", "exothermic", "endothermic", "heat of", "heat change", "calorimet", "hess", "bond energy", "thermochem", "!\\\\delta h"]),
    ("Rates of reaction and equilibrium", ["rate of reaction", "reaction rate", "equilibrium", "le chatelier", "catalyst", "activation energy", "collision", "order of reaction", "first order", "second order", "rate constant", "half-life of", "rate$"]),
    ("Electrochemistry", ["electrolys", "electrode", "electrolyte", "anode", "cathode", "cell$", "electroplat", "e\\.?m\\.?f", "faraday", "electrochem", "voltaic", "deposited", "current of", "coulomb"]),
    ("Oxidation and reduction (redox)", ["oxidation", "reduction", "oxidi[sz]", "reduc(ing|tant|ed)", "redox"]),
    ("Organic chemistry", ["alkane", "alkene", "alkyne", "alkanol", "alkanoic", "alkanal", "alkanone", "ethane", "ethene", "ethyne", "ethanol", "methane", "propane", "butane", "benzene", "organic", "hydrocarbon", "polymer", "ester", "saponif", "soap", "fats?$", "isomer", "homologous", "functional group", "petroleum", "cracking", "fermentation", "carbohydrate", "protein", "amino", "aromatic", "carbonyl", "aldehyde", "ketone", "carboxylic", "phenol", "starch", "sugar", "glucose", "methyl", "ethyl", "propyl", "butyl", "crude oil", "vulcani[sz]", "rubber", "nylon", "plastic", "detergent", "halogenoalkane"]),
    ("Qualitative analysis (tests for ions and gases)", ["flame test", "test for", "qualitative", "precipitate", "cation", "anion", "reagent", "confirm", "colour of the (flame|precipitate|gas)", "identify the (ion|gas|cation|anion)"]),
    ("Water, air and the environment", ["water$", "hardness", "air$", "pollut", "atmosphere", "ozone", "greenhouse", "acid rain", "harmattan", "treatment", "filter bed", "sewage", "potable", "environment"]),
    ("Mole concept and stoichiometry", ["mole$", "moles$", "molar", "avogadro", "empirical", "molecular formula", "relative (atomic|molecular|formula)", "mass of", "concentration", "mol dm", "mol/dm", "dilut", "percentage composition", "vapour density", "stoichiometr", "stp$", "g/mol", "volume of .* at"]),
    ("Acids, bases and salts", ["acid", "base$", "bases$", "alkali", "salt$", "salts$", "titrat", "ph$", "indicator", "neutrali", "buffer", "hydroxide", "hydrolysis"]),
    ("Chemical bonding", ["bond", "covalent", "ionic", "electrovalent", "metallic", "hydrogen bond", "van der waals", "dative", "coordinate", "polar", "lattice", "molecule shape", "geometry"]),
    ("Atomic structure and the periodic table", ["atom", "electron", "proton", "neutron", "isotope", "orbital", "shell", "ionization", "ionisation", "electronegativ", "periodic", "group [IVX0-9]", "period [0-9]", "atomic (number|mass)", "mass number", "nucle", "valen", "configuration", "radioactiv", "half-life", "alpha", "beta$", "gamma"]),
    ("States of matter and solubility", ["states? of matter", "solid", "liquid", "melting", "boiling point", "vapour pressure", "solubility", "crystal", "solute", "solvent", "solution", "suspension", "colloid", "emulsion", "particles"]),
    ("Non-metals and their compounds", ["non-metal", "chlorine", "halogen", "sulphur", "sulfur", "nitrogen", "ammonia", "nitric", "sulphuric", "hydrochloric", "oxygen", "hydrogen", "carbon", "noble gas", "haber", "contact process", "silicon", "phosphorus", "fluorine", "iodine", "bromine"]),
    ("Metals and their compounds", ["metal", "sodium", "potassium", "calcium", "magnesium", "alumin", "iron$", "copper", "zinc", "lead$", "tin$", "extraction", "ores?$", "alloy", "corros", "rust", "brine", "chlor-alkali", "solvay", "reactivity series", "steel", "silver", "mercury", "gold"]),
]

R["Biology"] = [
    # Names follow MySchool's Biology topic filter (24 syllabus topics, MySchool's order; their umbrella entry "Science of Living Things" is left out
    # because it would contain everything). The keyword terms are only a fallback; the real assignment is AI (tools/ai_topics.py, hints in topic_hints.json).
    ("Classification Or Organisation Of Life", ["classif", "taxonom", "kingdom", "phylum", "phyla", "species", "genus", "arthropod", "annelid", "mollus", "moss", "fern", "angiosperm", "gymnosperm", "monocot", "dicot", "vertebrate", "invertebrate", "mammal", "reptile", "amphibian", "pisces", "aves$", "nematode", "platyhelminth", "bryophyt", "pteridophyt", "thallophyt", "coelenterate", "binomial", "taxon", "living and non.living", "characteristics of living"]),
    ("Cell 1 : Living Unit - Structure", ["nucleus", "cytoplasm", "organelle", "mitochondri", "ribosome", "cell wall", "vacuole", "golgi", "endoplasmic", "chloroplast", "centriole", "cell structure", "cytology", "microscope", "cell$", "cells$"]),
    ("Cell 2 : Properties And Functions", ["osmosis", "diffusion", "active transport", "plasmolysis", "turgid", "flaccid", "membrane", "mitosis", "meiosis", "chromosome", "cell division", "enzyme", "permeab", "turgor"]),
    ("Cell, Tissue, Organ, System And Living Organism", ["tissue", "organ system", "levels? of organi", "unicellular", "multicellular", "specialised cell", "specialized cell", "organ$", "organs$"]),
    ("Basic Ecological Concepts", ["ecolog", "ecosystem", "biosphere", "abiotic", "biotic", "niche", "biome", "rain forest", "mangrove", "savanna", "desert", "environment", "quadrat", "transect", "xerophyte", "hydrophyte", "mesophyte", "vegetation", "climate", "community", "symbio", "commensal", "mutualis", "predat", "prey$"]),
    ("Functioning Ecosystem", ["food (chain|web)", "trophic", "pyramid of", "energy flow", "biomass", "producer", "consumer", "decomposer", "nitrogen cycle", "carbon cycle", "water cycle", "nutrient cycl", "saprophyt", "autotroph", "heterotroph", "herbivore", "carnivore", "omnivore"]),
    ("Ecological Management", ["conservation", "pollut", "deforest", "erosion", "biodivers", "sewage", "waste", "soil", "humus", "fertilizer", "natural resource", "endangered", "wildlife", "reforest", "afforest", "greenhouse", "global warming", "ozone", "acid rain", "refuse", "recycl", "bush burning", "overgrazing"]),
    ("Ecology Of Population", ["population", "succession", "density.dependent", "birth rate", "death rate", "overcrowd", "migration", "carrying capacity", "census", "competition"]),
    ("Aquatic And Terrestrial Habitat", ["aquatic", "terrestrial", "habitat", "fresh ?water", "marine", "pond", "lake", "stream", "estuary", "lagoon", "ocean", "burrow"]),
    ("Introduction To Micro-Organisms", ["micro.?organism", "microbe", "bacteria", "virus", "fungi", "fungus", "yeast", "algae", "protozoa", "fermentation", "mould", "mold"]),
    ("Micro-Organisms And Health", ["disease", "parasit", "malaria", "vector", "pathogen", "infect", "immun", "vaccin", "mosquito", "tapeworm", "schistosom", "tsetse", "cholera", "typhoid", "hiv", "aids$", "antibiotic", "hygiene"]),
    ("Nutrition / Photosynthesis / Food Substances", ["photosynth", "chlorophyll", "light reaction", "mineral salt", "chlorosis", "nitrogen fixation", "legume", "hydroponic", "macronutrient", "micronutrient", "calvin", "starch test", "food test", "benedict", "biuret", "carbohydrate", "protein", "lipid", "vitamin", "deficien", "kwashiorkor", "marasmus", "scurvy", "rickets", "balanced diet", "diet", "leaf$", "leaves$", "fats?$"]),
    ("Feeding Mechanism / Digestive System", ["digest", "stomach", "intestin", "saliva", "bile", "liver", "teeth", "tooth", "dentition", "feeding", "mouthpart", "mouth$"]),
    ("Transport System And Mechanism", ["blood", "circulat", "heart", "artery", "arteries", "vein", "capillar", "lymph", "plasma", "haemoglobin", "hemoglobin", "red cell", "white cell", "platelet", "clotting", "xylem", "phloem", "translocation", "transpiration", "pulse", "rhesus"]),
    ("Gaseous Exchange / Respiratory System", ["respir", "breath", "lung", "gill", "spiracle", "trachea", "alveol", "anaerobic", "aerobic", "atp$", "glycolysis", "krebs", "gaseous exchange", "diaphragm", "intercostal", "oxygen debt", "stomata", "stoma$", "ribs?$"]),
    ("Sexual Reproduction: System / Behaviours", ["reproduc", "fertili", "gamete", "ovum", "sperm", "zygote", "embryo", "placenta", "menstru", "pregnan", "puberty", "testis", "ovary", "uterus", "gestation", "lactation", "contracepti", "sexual", "courtship", "mating", "stamen", "carpel", "sepal", "petal", "flower", "pollinat", "pollen", "binary fission", "budding", "vegetative", "propagation", "regenerat"]),
    ("Development Of New Organisms / Fruits", ["germinat", "seed$", "seeds$", "fruit", "dispersal", "metamorphosis", "larva", "pupa", "growth", "spore", "ovule", "dormancy"]),
    ("Regulation Of The Internal Environment", ["homeostasis", "osmoregulat", "thermoregulat", "body temperature", "blood sugar", "insulin", "glucose level", "antidiuretic", "hypothalamus"]),
    ("Nervous Coordination", ["nerv", "neuron", "brain", "spinal", "reflex", "hormone", "endocrine", "gland", "thyroid", "adrenaline", "pituitary", "stimul", "tropism", "auxin", "coordination", "behaviou?r"]),
    ("Sensory Receptors And Organs", ["eye$", "ear$", "sense organ", "retina", "taste", "smell", "vision", "auditory", "receptor", "cochlea", "pupil"]),
    ("Variations / Adaptation For Survival / Evolution", ["variation", "evolution", "natural selection", "darwin", "lamarck", "fossil", "adaptation", "observable features", "survival of the fittest", "speciation"]),
    ("Genetics: The Science Of Heredity", ["genetic", "heredit", "gene$", "genes$", "allele", "dominant", "recessive", "genotype", "phenotype", "dna$", "rna$", "mendel", "monohybrid", "dihybrid", "haemophilia", "sickle", "hybrid", "trait", "mutation", "linkage", "sex.linked"]),
    ("Excretory Systems And Mechanisms", ["excret", "kidney", "nephron", "urine", "urea$", "skin$", "sweat", "bladder", "ureter"]),
    ("Supporting Systems And Mechanisms", ["skeleton", "bone", "muscle", "joint", "cartilage", "ligament", "tendon", "locomotion", "vertebra", "skull", "antagonistic", "hydrostatic", "exoskeleton", "femur", "humerus", "pelvic", "pectoral"]),
]

R["Economics"] = [
    ("Basic concepts and scarcity", ["scarcity", "opportunity cost", "scale of preference", "wants?$", "economic (problem|system|goods?)", "free goods?", "positive economics", "normative", "production possibility", "ppc$", "factors? of production", "economic resources", "definition of economics"]),
    ("Statistics and tools of economic analysis", ["median", "frequency", "pie chart", "bar chart", "histogram", "statistic", "index number", "tools of (economic )?analysis", "mean\\M", "mode\\M"]),
    ("Economic systems and reforms", ["capitalis", "socialis", "communis", "mixed economy", "planned economy", "market economy", "free enterprise", "command economy", "privati[sz]ation", "commerciali[sz]ation", "indigeni[sz]ation", "liberali[sz]ation", "deregulat"]),
    ("Market structures", ["monopoly", "monopsony", "perfect competition", "oligopoly", "imperfect", "duopoly", "monopolistic", "cartel", "price discrimination", "market structure", "firm in the (short|long) run"]),
    ("Demand and supply", ["demand", "supply", "equilibrium price", "price (mechanism|control|ceiling|floor)", "elasticity", "elastic$", "inelastic", "market price", "substitute", "complementary", "normal good", "inferior good", "giffen", "shift"]),
    ("International trade and finance", ["export", "import", "balance of (trade|payment)", "terms of trade", "tariff", "comparative (cost|advantage)", "absolute advantage", "exchange rate", "foreign exchange", "devaluation", "wto$", "ecowas", "opec", "imf$", "world bank", "protection", "quota", "dumping", "free trade", "customs union", "common market", "afdb"]),
    ("Public finance and taxation", ["tax", "budget", "fiscal", "public (finance|debt|expenditure)", "subsid", "national debt", "deficit", "surplus", "progressive", "regressive", "vat$", "government (revenue|spending|expenditure)"]),
    ("Money and banking", ["money", "bank", "cheque", "credit", "loan", "inflation", "deflation", "currency", "monetary", "liquidity", "discount house", "stock exchange", "capital market", "money market", "treasury", "securit", "interest rate", "naira", "financial", "mortgage", "bureau de change", "cbn$", "barter"]),
    ("National income", ["national income", "gdp$", "gnp$", "nnp$", "gross domestic", "gross national", "per capita", "circular flow", "income determination", "consumption function", "savings$", "investment", "multiplier", "net national"]),
    ("Population and labour", ["population", "demograph", "birth rate", "death rate", "labour force", "unemployment", "migration", "dependen", "life expectancy", "manpower", "over.?populat", "under.?populat", "working age", "trade union", "wage"]),
    ("Agriculture, industry and development", ["agricultur", "farm", "industr", "manufactur", "development", "developing", "underdevelop", "economic growth", "poverty", "nepad", "petroleum", "oil$", "mineral", "natural resource", "location of industry", "rural", "urban", "tourism", "small.scale", "import substitution", "globali[sz]ation", "food security"]),
    ("Production, costs and revenue", ["production", "cost$", "costs$", "output", "revenue", "profit", "diminishing", "returns to scale", "fixed cost", "variable cost", "marginal", "total product", "division of labour", "specialis", "specializ", "labour", "capital$", "entrepreneur", "firm", "input", "productivity", "economies of scale", "isoquant", "factor"]),
]

R["Government"] = [
    ("Local government", ["local government", "local authority", "decentrali", "devolution", "deconcentration", "traditional council", "councillor", "ward$"]),
    ("Foreign policy and international organisations", ["foreign policy", "international relations", "un$", "united nations", "au$", "african union", "oau$", "ecowas", "commonwealth", "opec", "nam$", "non-aligned", "nepad", "diplomat", "league of nations", "nato", "intergovernmental", "world bank", "imf$", "pan-africa", "apartheid", "treaty", "ambassador", "peace.?keeping", "security council", "general assembly", "world court", "icj$", "wto$", "bilateral", "multilateral", "israel"]),
    ("Pre-colonial political systems", ["hausa", "fulani", "yoruba", "igbo", "oyo", "caliphate", "emir", "obi$", "alaafin", "bornu", "kanem", "tiv", "jukun", "pre-colonial", "traditional ruler", "ijaw", "idoma", "segmentary", "wazir", "ajele", "osu$", "ogboni", "oba$", "sokoto", "jihad", "age grade", "benin", "chiefta"]),
    ("Colonial rule, nationalism and constitutional development", ["colonial", "indirect rule", "lugard", "amalgamation", "clifford", "richards", "macpherson", "lyttleton", "independence", "nationalist", "azikiwe", "awolowo", "herbert macaulay", "nca$", "ncnc$", "first republic", "second republic", "third republic", "civil war", "biafra", "constituent assembly", "constitution of (19)?(60|63|79|89|99)", "military (regime|rule|coup)", "coup", "babangida", "abacha", "obasanjo", "gowon", "buhari", "murtala", "shagari", "abiola", "decree", "federal character", "revenue allocation", "state creation", "nigeria", "abuja"]),
    ("Political ideologies", ["capitalism", "socialism", "communism", "fascis", "feudalism", "anarchism", "totalitarian", "ideolog", "marxis", "nazi", "welfarism", "imperialism"]),
    ("Constitutions and the rule of law", ["constitution", "rule of law", "separation of powers", "checks and balances", "judicial review", "amendment", "unwritten", "rigid", "flexible", "supremacy"]),
    ("Organs of government and public service", ["legislat", "executive", "judiciary", "court", "judge", "parliament", "senate", "house of", "national assembly", "speaker", "veto", "bill$", "committee", "prerogative", "impeach", "civil service", "bureaucra", "public corporation", "public service", "parastatal", "ombudsman", "civil servant"]),
    ("Political parties, elections and pressure groups", ["party", "parties", "election", "electoral", "vot", "franchise", "suffrage", "ballot", "campaign", "manifesto", "pressure group", "inec$", "referendum", "plebiscite", "constituency", "census", "political (apathy|culture|socialization)", "public opinion", "media", "civil society", "lobby", "censorship", "gerrymander", "proportional representation"]),
    ("Forms of government and federalism", ["federal", "unitary", "confederat", "presidential", "parliamentary", "cabinet", "monarch", "democracy", "dictatorship", "military", "autocra", "oligarch", "bicameral", "unicameral", "republic", "aristocra", "theocra", "diarchy", "dyarchy", "head of state", "prime minister"]),
    ("Citizenship, rights and duties", ["citizen", "rights?$", "duties", "naturali[sz]", "liberty", "freedom", "human rights", "dual citizenship", "stateless", "alien"]),
    ("Basic concepts (state, power, authority)", ["state$", "sovereign", "power$", "authority", "legitimacy", "nation$", "nationalism", "society", "justice", "equality", "political science", "government$"]),
]

R["Commerce"] = [
    ("Insurance", ["insur", "premium", "polic(y|ies)", "assur", "indemnity", "utmost good faith", "insurable interest", "subrogation", "proximate cause", "claim"]),
    ("Banking and finance", ["bank", "cheque", "credit", "loan", "overdraft", "draft$", "finance", "saving", "mortgage", "money", "currency", "deposit", "capital market", "stock exchange", "discount house", "building society", "postal order", "money order", "atm$", "debit", "pensions?$"]),
    ("Foreign trade", ["export", "import", "customs", "bill of lading", "tariff", "free trade", "balance of (trade|payment)", "entrepot", "re-?export", "pro forma", "letter of credit", "dumping", "quota", "certificate of origin", "free port", "clearing", "forwarding", "barter", "lake chad", "ecowas", "opec", "wto"]),
    ("Documents of trade", ["invoice", "receipt", "quotation", "debit note", "credit note", "delivery note", "catalogue", "tender", "cash discount", "trade discount", "terms of (sale|payment)", "cod$", "cif$", "fob$", "carriage paid", "ex-?works", "cash on delivery", "despatch", "consignment", "order$"]),
    ("Law of contract, agency and consumer protection", ["contract", "agency", "agent$", "legal", "offer and acceptance", "consideration", "breach", "guarantee", "bailment", "negotiable", "sale of goods", "consumer (protection|right)", "nafdac", "son$", "legislat"]),
    ("Business units and ownership", ["sole proprietor", "partnership", "limited liability", "joint stock", "compan(y|ies)", "cooperative", "co-operative", "public corporation", "privatis", "incorporat", "memorandum", "articles of association", "share$", "shares$", "debenture", "shareholder", "dividend", "prospectus", "business (unit|organi[sz]ation|name)", "partner", "franchise", "conglomerate", "merger", "holding", "takeover", "liquidat", "winding"]),
    ("Advertising, marketing and sales promotion", ["advertis", "promotion", "marketing", "brand", "packag", "public relations", "pricing", "market research", "marketing mix", "personal selling", "trade fair", "exhibition", "sales"]),
    ("Home trade (retail and wholesale)", ["retail", "wholesal", "home trade", "middleman", "middlemen", "hawker", "department(al)? store", "supermarket", "chain store", "mail order", "hire purchase", "vending", "cash and carry", "distribut", "channel", "consumer"]),
    ("Warehousing", ["warehous", "storage", "bond$", "bonded", "cold room", "depot", "stock$", "inventory", "fumigat"]),
    ("Transport and communication", ["transport", "railway", "road$", "air$", "aviation", "shipping", "pipeline", "carriage", "vessel", "cargo", "freight", "communicat", "telephone", "mail$", "post$", "postal", "telegram", "internet", "fax", "telex", "gsm", "courier", "broadband", "mobile", "satellite", "nipost", "nitel"]),
    ("Business management and environment", ["management", "personnel", "motivation", "leader", "manager", "delegation", "recruit", "social responsibility", "code of conduct", "business (ethics|environment)", "pollution", "trade union", "employer", "employee", "staff", "wages?$", "workers", "department", "computer", "technology", "structure", "line and staff", "decision"]),
    ("Production, trade and occupation", ["production", "occupation", "extractive", "manufactur", "construction", "industrial", "commercial", "direct service", "indirect service", "primary", "secondary", "tertiary", "factors of production", "division of labour", "specialisation", "mass production", "entrepreneur", "commerce$", "aids to trade", "hindrance", "trade$"]),
    ("Computers and ICT in business", ["computer", "virus", "operating system", "software", "hardware", "internet", "e-commerce", "antivirus", "avast", "ict\\M", "database", "spreadsheet"]),
    ("Tourism", ["touris", "hotel", "inbound", "outbound", "travel agen"]),
]

R["Accounting"] = [
    ("Public sector accounting", ["government", "public sector", "consolidated revenue", "treasury", "auditor.general", "appropriation act", "federation account", "vote$", "warrant", "financial regulation", "public accounts", "accountant.general", "local government", "virement", "recurrent"]),
    ("Club and non-profit accounts", ["club$", "society$", "subscription", "receipts and payments", "income and expenditure", "non-profit", "accumulated fund", "entrance fee", "life membership", "donation", "non.trading"]),
    ("Partnership accounts", ["partnership", "partner", "appropriation", "dissolution", "realisation account", "interest on (capital|drawings)", "profit sharing", "revaluation account", "admission", "retirement of a partner"]),
    ("Company accounts", ["limited liability", "company", "debenture", "dividend", "reserve", "rights issue", "bonus issue", "preference", "ordinary share", "share capital", "authori[sz]ed", "issued", "calls$", "forfeit", "retained", "corporation tax", "liquidation", "merger", "capital reserve", "director", "share$", "shares$"]),
    ("Incomplete records and single entry", ["incomplete record", "single entry", "statement of affairs", "conversion", "margin$", "mark-?up", "net worth", "opening capital"]),
    ("Manufacturing and cost accounting", ["manufactur", "prime cost", "factory", "cost accounting", "overhead", "absorption", "marginal costing", "break-even", "budget", "standard cost", "variance", "job costing", "process costing", "direct (material|labour|cost|expenses)", "indirect", "work in progress", "finished goods", "raw material", "contribution", "cost (unit|centre|center)", "fixed cost", "variable cost", "unit cost", "costing", "fifo", "lifo", "average cost", "stock valuation", "management accounting", "stores"]),
    ("Ratios, cash flow and interpretation", ["ratio", "liquidity", "turnover", "cash flow", "source and application of funds", "funds flow", "gearing", "return on", "current ratio", "acid test", "quick ratio", "interpretation", "earnings per share", "dividend cover", "financial statement", "statement of cash flow", "funds statement"]),
    ("Depreciation and disposal of assets", ["depreciat", "disposal", "residual", "scrap", "straight.line", "reducing balance", "revaluation", "amorti[sz]", "fixed asset", "trade-in", "impairment"]),
    ("Errors, suspense and control accounts", ["error", "rectif", "suspense", "control account", "bank reconciliation", "reconcil", "correction", "compensating", "omission", "transposition", "cash book balance", "uncredited", "unpresented", "dishonou?red"]),
    ("Books of original entry and ledgers", ["ledger", "journal", "double entry", "debit", "credit$", "cash book", "petty cash", "imprest", "purchases? (day )?book", "sales (day )?book", "returns (inward|outward)", "discount (allowed|received)", "posting", "trial balance"]),
    ("Branch and departmental accounts", ["branch", "head office", "departmental", "inter.?branch", "goods sent to"]),
    ("Final accounts of a sole trader", ["trading account", "profit and loss", "balance sheet", "gross profit", "net profit", "stock$", "inventory", "cost of (goods|sales)", "final accounts", "adjustment", "accrued", "prepaid", "prepayment", "bad debt", "provision", "carriage", "drawings", "current asset", "working capital", "current liabilit", "writing off", "doubtful", "goodwill", "income statement", "statement of financial position"]),
    ("Auditing, ethics and standards", ["audit", "fraud", "code of ethics", "professional", "ican$", "anan$", "ethic", "internal control", "statutory", "compliance", "financial reporting", "ifrs", "ias$", "gaap", "accounting standard", "nasb", "frcn"]),
    ("Accounting concepts and principles", ["concept", "convention", "principle", "going concern", "materiality", "consistency", "prudence", "historical cost", "matching", "accrual", "realisation", "objectivity", "duality", "money measurement", "business entity", "accounting equation", "asset", "liabilit", "capital$", "book-?keeping", "document", "voucher", "accounting$"]),
    ("Computers and data processing", ["computer", "data processing", "spreadsheet", "database", "input device", "output device", "software", "hardware", "garbage", "debugging", "down.?time", "cyber"]),
]

R["Geography"] = [
    ("Latitude, longitude and time", ["longitude", "latitude", "greenwich", "standard time", "date line", "time zone", "meridian", "grid reference", "degrees? (north|south|east|west)", "!\\m(time).*(noon|am|pm|[0-9])"]),
    ("Map reading and representation", ["map$", "maps$", "scale", "contour", "representative", "compass", "bearing", "legend", "projection", "cartograph", "survey", "photograph", "remote sensing", "gis$", "graph$", "statistical", "pie", "chart", "transect", "histogram", "dot map", "choropleth", "isoline", "relief", "gradient", "intervisib", "spot height", "profile"]),
    ("The earth and solar system", ["solar system", "planet", "sun$", "moon$", "eclipse", "rotation", "revolution", "satellite", "equinox", "solstice", "seasons?$", "tilt", "circle of illumination", "galaxy", "day and night", "comet", "asteroid", "meteor", "universe", "zenith", "orbit", "perihelion", "aphelion", "shape of the earth", "geoid", "tropic", "arctic circle", "antarctic circle", "equator"]),
    ("Rocks and the structure of the earth", ["rock", "igneous", "sedimentary", "metamorphic", "granite", "limestone", "basalt", "gneiss", "marble", "sandstone", "quartzite", "shale", "crust", "mantle", "core$", "plate tecton", "continental drift", "fold", "fault", "volcan", "earthquake", "seismic", "rift valley", "horst", "mountain", "plateau", "plain$", "batholith", "lava", "intrusive", "extrusive", "magma", "dyke", "sill$", "caldera", "geyser", "tectonic", "epicentre", "mineral"]),
    ("Weathering, erosion and landforms", ["weathering", "erosion", "deposition", "river", "valley", "waterfall", "meander", "delta", "flood.?plain", "oxbow", "gorge", "glacier", "glacial", "ice sheet", "moraine", "cirque", "arete", "dune", "cave", "karst", "stalactite", "coast", "cliff", "beach", "spit$", "lagoon", "mass wasting", "landslide", "landform", "drainage", "tributar", "confluence", "watershed", "escarpment", "inselberg", "mesa", "butte", "exfoliation", "carbonation", "gully", "gullies", "crater", "basin", "estuar", "fjord", "levee", "rapids", "tidal"]),
    ("Weather and climate", ["weather", "climate", "rain", "temperature", "humidity", "pressure", "wind", "harmattan", "monsoon", "front$", "cyclone", "anticyclone", "moisture", "precipitation", "cloud", "fog", "dew", "frost", "hail", "stevenson", "rain gauge", "anemometer", "barometer", "hygrometer", "thermometer", "atmosphere", "climatic", "mediterranean", "equatorial", "tropical", "temperate", "trade wind", "itd$", "convectional", "relief rain", "el nino", "greenhouse", "global warming", "ozone"]),
    ("Vegetation", ["vegetation", "forest", "grassland", "savanna", "rainforest", "mangrove", "swamp", "tundra", "taiga", "deciduous", "evergreen", "shrub", "xerophyt", "biome", "afforestation", "deforestation", "reforestation", "timber", "tree$", "trees$"]),
    ("Soils", ["soil", "humus", "loam", "clay$", "sand$", "silt", "laterite", "horizon", "leaching", "fertility", "parent material", "texture", "podzol", "chernozem"]),
    ("Population and settlement", ["population", "density", "migration", "census", "birth rate", "death rate", "settlement", "urban", "rural", "urbani[sz]ation", "town$", "city$", "village", "hamlet", "conurbation", "metropolis", "demograph", "life expectancy", "mortality", "nucleated", "dispersed", "linear", "hierarchy", "central place", "refugee", "over.?population"]),
    ("Agriculture and land use", ["agricultur", "farming", "crop", "cocoa", "palm", "rubber", "cotton", "groundnut", "maize", "rice$", "yam$", "cassava", "plantation", "shifting", "mixed farming", "livestock", "pastoral", "nomadic", "poultry", "fisher", "irrigation", "land tenure", "land use", "forestry", "horticulture", "extensive", "intensive", "land reform", "green revolution"]),
    ("Industry, mining and energy", ["manufactur", "industr", "mining", "petroleum", "coal", "iron ore", "tin$", "hydro", "electric", "energy", "natural gas", "power$", "aluminium", "steel", "textile", "cement", "dam$", "tourism", "resource"]),
    ("Transport, communication and trade", ["transport", "trade$", "railway", "road$", "port$", "harbour", "airport", "communication", "import", "export", "commodity", "ecowas", "opec", "water transport", "canal", "pipeline"]),
    ("Environment, pollution and conservation", ["pollution", "environmental resource", "conservation", "photograph", "environmental", "climate change", "global warming", "deforestation"]),
    ("Regional geography (Nigeria, Africa, world)", ["nigeria", "west africa", "africa", "chad$", "niger$", "benue", "jos plateau", "lagos", "kano", "abuja", "kainji", "congo", "sahara", "sahel", "nile", "zambezi", "kalahari", "lake (victoria|chad|volta)", "volta", "ghana", "madagascar", "kilimanjaro", "continent", "brazil", "india", "china", "usa$", "europe", "asia", "america", "canada", "russia", "japan", "regional"]),
]

R["Civic Education"] = [
    ("Human rights", ["human right", "rights?$", "fundamental", "freedom", "liberty", "discriminat", "detention", "arrest"]),
    ("Democracy, elections and good governance", ["democra", "election", "vot", "political part", "franchise", "polling", "rule of law", "federal", "separation of power", "legislat", "executive", "judiciary", "constitution", "governance", "transparency", "accountab", "corrupt", "efcc", "icpc", "public office", "code of conduct", "public service"]),
    ("Social vices and public health", ["drug", "hiv", "aids$", "cult", "traffick", "nafdac", "ndlea", "bullying", "violen", "abuse", "pollut", "rape", "harassment", "std$", "vice$", "gambling", "alcohol", "smoking", "tobacco", "crime", "kidnap", "terror", "cybercrime", "yahoo", "criminal", "ebola", "covid", "epidemic", "disease"]),
    ("Road safety and law enforcement", ["traffic", "road", "motor", "okada", "seat belt", "frsc", "police", "nscdc", "customs", "immigration", "law enforcement"]),
    ("Civil society and international relations", ["civil society", "ngo$", "non-governmental", "un$", "nepad", "au$", "ecowas", "commonwealth", "dependency", "donor", "global", "international", "world bank", "imf$"]),
    ("Citizenship and national symbols", ["citizen", "naturali", "nationality", "responsibilit", "dutie", "obligation", "patriot", "allegiance", "national (pledge|anthem|symbol|flag)", "coat of arms", "national ethos", "ethnic", "unity"]),
    ("Values and family life", ["honest", "integrity", "discipline", "respect", "tolerance", "justice", "peace", "conflict", "teamwork", "cooperation", "charity", "value", "moral", "family", "parent", "child", "marriage", "friendship", "peer", "volunteer", "community", "neighbour", "self-reliance", "hard work", "courtesy", "love$"]),
]

R["Agricultural Science"] = [
    ("Soil science and fertility", ["soil", "humus", "fertili[sz]er", "manure", "liming", "ph$", "loam", "leaching", "erosion", "irrigation", "drainage", "nutrient", "compost", "mulch", "tillage", "plough", "nitrogen", "phosphorus", "potassium", "npk", "laterit", "clay$", "sand$", "water table", "capillary"]),
    ("Pests, diseases and weeds", ["pest", "disease", "insecticide", "pesticide", "herbicide", "fungicide", "weed", "virus", "parasite", "nematode", "vector", "vaccin", "quarantine", "tick$", "mite", "worm", "locust", "weevil", "mosaic", "blight", "rust$", "mildew", "wilt", "rot$", "coccidiosis", "newcastle", "trypanosom", "tsetse", "dipping", "disinfect", "pathogen", "symptom"]),
    ("Genetics and breeding", ["genetic", "breed", "hybrid", "selection", "crossing", "inbreeding", "mutation", "gene$", "chromosome", "dominant", "recessive", "allele", "heredit", "variety", "cultivar", "improvement", "trait", "dna$"]),
    ("Farm tools, machinery and structures", ["tractor", "machinery", "implement", "harrow", "cutlass", "hoe$", "sprayer", "planter", "harvester", "farm tool", "mechani[sz]ation", "engine", "combine", "tool$", "tools$", "maintenance", "trailer", "farm (building|house)", "barn", "shed$", "silo", "granary"]),
    ("Animal production (livestock, poultry, fish)", ["livestock", "animal", "cattle", "goat", "sheep", "pig$", "poultry", "chicken", "chick$", "broiler", "layer$", "rabbit", "fish", "pond", "feed", "ration", "ruminant", "milk", "beef", "dairy", "pasture", "grazing", "forage", "fodder", "silage", "hay$", "honey", "bee$", "apiculture", "gestation", "incubat", "brooder", "brooding", "meat", "eggs?$", "horse", "herd", "flock", "husbandry", "calf", "calves", "farrow", "carcass", "slaughter", "fisheries", "aquaculture", "fingerling", "hatch"]),
    ("Agricultural economics and extension", ["cooperative", "farm (management|record|budget|business|family|size|inputs)", "marketing", "credit", "loan", "extension", "land tenure", "land reform", "land use", "association", "capital$", "labour", "management", "record", "subsid", "development", "price", "demand", "supply", "income", "profit", "risk", "market", "rural", "objectives? of agriculture", "importance of agriculture", "problems of (agriculture|farm)", "food security", "fao$", "bank of agric", "polic(y|ies)", "government", "export", "import"]),
    ("Crop production", ["crop", "plant", "seed", "germinat", "planting", "harvest", "seedling", "nursery", "transplant", "fallow", "rotation", "shifting", "mixed", "propagation", "stem$", "root$", "tuber", "cereal", "legume", "vegetable", "fruit", "cash crop", "food crop", "cocoa", "coffee", "rubber", "oil palm", "cassava", "yam$", "maize", "rice$", "sorghum", "millet", "cowpea", "groundnut", "soyabean", "cotton", "tobacco", "banana", "plantain", "citrus", "pineapple", "tomato", "pepper", "onion", "botanical", "storage", "processing", "farming", "farm$", "agricultur", "growth", "forest", "timber", "forestry", "conservation", "taungya", "afforest"]),
]

R["Christian Religious Studies"] = [
    ("Creation and early history", ["adam", "eve$", "creation", "garden of eden", "cain", "abel$", "noah", "flood", "babel", "fall of man", "serpent", "seth$"]),
    ("The patriarchs", ["abraham", "abram", "sarah", "isaac", "rebecc", "jacob", "esau", "joseph$", "potiphar", "lot$", "hagar", "ishmael", "melchizedek", "patriarch", "circumcision", "bethel", "laban", "benjamin", "judah", "reuben", "dinah", "tamar", "sodom"]),
    ("Moses, the exodus and the judges", ["moses", "exodus", "pharaoh", "plagues?$", "passover", "sinai", "ten commandments", "burning bush", "aaron", "joshua", "jordan", "jericho", "canaan", "wilderness", "manna", "covenant", "red sea", "tabernacle", "gideon", "samson", "deborah", "judges?$", "ruth$", "naomi", "hannah", "eli$"]),
    ("Kings and prophets of Israel", ["saul$", "david", "solomon", "samuel", "kings?$", "kingdom", "temple", "rehoboam", "jeroboam", "elijah", "elisha", "ahab", "jezebel", "amos", "hosea", "isaiah", "jeremiah", "ezekiel", "daniel", "nehemiah", "ezra", "jonah", "micah", "prophet", "nathan", "bathsheba", "goliath", "josiah", "hezekiah", "exile", "babylon", "haggai", "zechariah", "malachi", "joel", "mount carmel", "baal", "naboth", "shadrach", "nebuchadnezzar", "belshazzar", "darius", "esther", "mordecai", "haman"]),
    ("Jesus: birth, ministry, death and resurrection", ["jesus", "christ$", "nazareth", "bethlehem", "mary$", "john the baptist", "baptism", "temptation", "disciple", "parable", "miracle", "crucifixion", "resurrection", "ascension", "last supper", "gethsemane", "pilate", "herod", "cross$", "transfigur", "gospel", "peter$", "judas", "lazarus", "zacchaeus", "nicodemus", "bartimaeus", "pharisee", "sadducee", "sermon on the mount", "beatitude", "messiah", "son of man", "lord's prayer", "capernaum", "galilee", "cana$", "wise men", "annunciation", "elizabeth", "simeon", "five thousand", "good samaritan", "prodigal", "kingdom of god"]),
    ("The early church and Paul's letters", ["acts of the apostles", "pentecost", "holy spirit", "paul$", "damascus", "barnabas", "stephen", "philip$", "cornelius", "antioch", "council of jerusalem", "corinth", "galatia", "ephesus", "philippi", "thessalonica", "rome$", "timothy", "titus", "philemon", "revelation", "epistle", "apostle", "church$", "fellowship", "spiritual gifts", "christian", "colossians", "hebrews", "james$", "jude$", "tongues", "ananias", "sapphira", "silas", "lydia", "priscilla", "aquila", "apollos", "fruit of the spirit"]),
    ("Christian living and moral teaching", ["marriage", "divorce", "family", "parent", "child", "work$", "dignity of labour", "leadership", "honesty", "forgiveness", "love$", "faith", "charity", "obedience", "moral", "sin$", "salvation", "repent", "prayer", "fasting", "stewardship", "tithe", "poverty", "rich$", "civic", "government", "authority", "submission", "temperance", "chastity", "corrupt", "sexual", "drug", "death", "judgement", "heaven", "justice", "peace", "humility", "patience", "generosity", "suffering", "persecution", "wealth", "nepotism", "bribery", "politic", "cultism", "polygamy", "widow", "orphan"]),
]

R["Literature in English"] = [
    ("Literary terms and principles", ["general literary principles", "literary term", "figure of speech", "simile", "metaphor", "personification", "hyperbole", "irony", "oxymoron", "alliteration", "assonance", "onomatopoeia", "symbolism", "allegory", "genre", "narrator", "point of view", "first person", "third person", "satire", "plot$", "theme$", "setting", "flashback", "characterisation", "catharsis", "hamartia", "tone$", "mood$", "pun$", "paradox", "antithesis", "epigram", "apostrophe", "pathos", "folklore", "epic", "fable", "legend", "tragicomedy", "melodrama", "farce", "imagery", "diction"]),
    ("Poetry", ["poem", "poet$", "poets$", "poetry", "stanza", "verse", "ode$", "elegy", "sonnet", "ballad", "lyric", "rhyme", "metre", "meter", "refrain", "couplet", "quatrain", "selected poems"]),
    ("Drama", ["play$", "drama", "act [IVX0-9]", "scene", "playwright", "tragedy", "comedy", "tragic hero", "protagonist", "dialogue", "monologue", "soliloquy", "aside$", "stage", "the lion and the jewel", "look back in anger", "romeo", "macbeth", "hamlet", "othello", "merchant of venice", "trials of brother jero", "the gods are not to blame", "death and the king's horseman", "doctor faustus"]),
    ("Prose (set texts)", ["from the novel", "novel$", "the life changer", "lekki headmaster", "wuthering heights", "the pearl", "things fall apart", "joys of motherhood", "the whale rider", "the river between", "funny boy", "americanah"]),
]

R["Computer Studies"] = [
    ("Security, ethics and safety", ["virus", "security", "hack", "password", "encrypt", "backup", "privacy", "copyright", "piracy", "malware", "cyber", "phishing", "fraud", "trojan", "worm$", "spyware", "firewall", "ethic", "ergonom", "safety", "licen[cs]e", "freeware", "shareware", "authenticat", "data protection", "biometric"]),
    ("Programming and algorithms", ["program", "flowchart", "algorithm", "basic$", "pascal", "fortran", "cobol", "python", "java", "loop", "variable", "data type", "statement", "syntax", "pseudocode", "debug", "language", "code$", "html", "structured", "array", "procedure", "source code", "machine language", "assembly", "high-level", "low-level"]),
    ("Networks and the internet", ["network", "internet", "www$", "web$", "website", "email", "e-mail", "browser", "url$", "lan$", "wan$", "man$", "topology", "protocol", "router", "http", "ip address", "server", "client", "bandwidth", "hyperlink", "download", "upload", "search engine", "host$", "domain", "cloud", "wifi", "wi-fi", "bluetooth", "wireless", "hub$", "switch$", "node$", "intranet", "extranet", "telecom", "gsm", "blog", "social media", "facebook"]),
    ("Data, number systems and databases", ["binary", "hexadecimal", "octal", "number system", "decimal", "base [0-9]", "data (processing|representation|capture|collection|validation|integrity|redundancy)", "information", "database", "field$", "record$", "file (organi[sz]ation|processing)", "batch", "real-time", "byte", "ascii", "ebcdic", "bcd$", "logic gate", "boolean", "data$"]),
    ("Software and operating systems", ["software", "operating system", "windows", "linux", "word processor", "spreadsheet", "powerpoint", "excel", "ms word", "application", "utility", "compiler", "interpreter", "assembler", "translator", "driver", "antivirus", "firmware", "file$", "folder", "gui$", "menu", "icon", "microsoft", "format", "shortcut", "copy", "paste", "undo", "cell$", "row$", "column", "formula"]),
    ("Computer hardware", ["hardware", "cpu$", "monitor", "keyboard", "mouse", "printer", "scanner", "ram$", "rom$", "memory", "disk", "storage", "motherboard", "processor", "input device", "output device", "peripheral", "flash", "usb", "port$", "screen", "plotter", "modem", "cache", "register", "bus$", "tape", "touch", "joystick", "light pen", "card reader"]),
    ("History and types of computers", ["generation", "vacuum tube", "transistor", "integrated circuit", "microprocessor", "abacus", "babbage", "pascaline", "hollerith", "eniac", "univac", "history", "mainframe", "minicomputer", "microcomputer", "supercomputer", "laptop", "palmtop", "types? of computer", "classification of computers", "analog", "digital", "hybrid", "computer system", "characteristics of", "advantage", "application areas"]),
]


def pattern(terms):
    """One Postgres regex for a topic: word-start matching for plain terms, raw regex for terms that start with '!'."""
    plain, raw = [], []
    for t in terms:
        if t.startswith("!"):
            raw.append(t[1:])
        elif t.endswith("$"):
            plain.append(t[:-1] + "\\M")
        else:
            plain.append(t)
    parts = []
    if plain:
        parts.append("\\m(" + "|".join(plain) + ")")
    parts.extend(raw)
    return "|".join(parts)


def sql_str(s):
    return "'" + s.replace("'", "''") + "'"


def check():
    for subject, topics in R.items():
        names = [t for t, _ in topics]
        assert len(names) == len(set(names)), f"duplicate topic in {subject}"
        for name, terms in topics:
            p = pattern(terms)
            # Python's re is close enough to catch typos (unbalanced brackets, bad escapes); \\m \\M \\y are Postgres-only
            try:
                re.compile(re.sub(r"\\[mMy]", r"\\b", p))
            except re.error as e:
                raise SystemExit(f"{subject} / {name}: {e}\n{p}")
    print(f"ok: {sum(len(v) for v in R.values())} topics in {len(R)} subjects")


def main():
    check()
    if "--check" in sys.argv:
        return
    out = ["-- GENERATED by tools/topics.py. Do not edit by hand: change the rules there and regenerate.",
           "-- Replaces the topic list and rules, then (re)assigns every question:  select pastq_assign_topics(true);",
           "begin;", "delete from public.pastq_topics;"]
    rows = []
    for subject, topics in R.items():
        for i, (topic, terms) in enumerate(topics, 1):
            rows.append(f"  ({sql_str(subject)}, {sql_str(topic)}, {i}, {sql_str(pattern(terms))})")
    out.append("insert into public.pastq_topics (subject, topic, sort, pattern) values\n" + ",\n".join(rows) + ";")
    out.append("commit;")
    path = os.path.join(os.path.dirname(__file__), "..", "supabase", "migrations", "20261206_pastq_topics_rules.sql")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    print("wrote", os.path.normpath(path))


if __name__ == "__main__":
    main()
