-- Biology now uses MySchool's 24 syllabus topics (was 18). Applied 2026-12-07 together with an AI re-assignment of every Biology question
-- (tools/ai_topics.py). Old topics were backed up in pastq_topic_backup_20261207 (RLS on, no policies).
begin;
delete from public.pastq_topics where subject='Biology';
insert into public.pastq_topics (subject, topic, sort, pattern) values
  ('Biology', 'Classification Or Organisation Of Life', 1, '\m(classif|taxonom|kingdom|phylum|phyla|species|genus|arthropod|annelid|mollus|moss|fern|angiosperm|gymnosperm|monocot|dicot|vertebrate|invertebrate|mammal|reptile|amphibian|pisces|aves\M|nematode|platyhelminth|bryophyt|pteridophyt|thallophyt|coelenterate|binomial|taxon|living and non.living|characteristics of living)'),
  ('Biology', 'Cell 1 : Living Unit - Structure', 2, '\m(nucleus|cytoplasm|organelle|mitochondri|ribosome|cell wall|vacuole|golgi|endoplasmic|chloroplast|centriole|cell structure|cytology|microscope|cell\M|cells\M)'),
  ('Biology', 'Cell 2 : Properties And Functions', 3, '\m(osmosis|diffusion|active transport|plasmolysis|turgid|flaccid|membrane|mitosis|meiosis|chromosome|cell division|enzyme|permeab|turgor)'),
  ('Biology', 'Cell, Tissue, Organ, System And Living Organism', 4, '\m(tissue|organ system|levels? of organi|unicellular|multicellular|specialised cell|specialized cell|organ\M|organs\M)'),
  ('Biology', 'Basic Ecological Concepts', 5, '\m(ecolog|ecosystem|biosphere|abiotic|biotic|niche|biome|rain forest|mangrove|savanna|desert|environment|quadrat|transect|xerophyte|hydrophyte|mesophyte|vegetation|climate|community|symbio|commensal|mutualis|predat|prey\M)'),
  ('Biology', 'Functioning Ecosystem', 6, '\m(food (chain|web)|trophic|pyramid of|energy flow|biomass|producer|consumer|decomposer|nitrogen cycle|carbon cycle|water cycle|nutrient cycl|saprophyt|autotroph|heterotroph|herbivore|carnivore|omnivore)'),
  ('Biology', 'Ecological Management', 7, '\m(conservation|pollut|deforest|erosion|biodivers|sewage|waste|soil|humus|fertilizer|natural resource|endangered|wildlife|reforest|afforest|greenhouse|global warming|ozone|acid rain|refuse|recycl|bush burning|overgrazing)'),
  ('Biology', 'Ecology Of Population', 8, '\m(population|succession|density.dependent|birth rate|death rate|overcrowd|migration|carrying capacity|census|competition)'),
  ('Biology', 'Aquatic And Terrestrial Habitat', 9, '\m(aquatic|terrestrial|habitat|fresh ?water|marine|pond|lake|stream|estuary|lagoon|ocean|burrow)'),
  ('Biology', 'Introduction To Micro-Organisms', 10, '\m(micro.?organism|microbe|bacteria|virus|fungi|fungus|yeast|algae|protozoa|fermentation|mould|mold)'),
  ('Biology', 'Micro-Organisms And Health', 11, '\m(disease|parasit|malaria|vector|pathogen|infect|immun|vaccin|mosquito|tapeworm|schistosom|tsetse|cholera|typhoid|hiv|aids\M|antibiotic|hygiene)'),
  ('Biology', 'Nutrition / Photosynthesis / Food Substances', 12, '\m(photosynth|chlorophyll|light reaction|mineral salt|chlorosis|nitrogen fixation|legume|hydroponic|macronutrient|micronutrient|calvin|starch test|food test|benedict|biuret|carbohydrate|protein|lipid|vitamin|deficien|kwashiorkor|marasmus|scurvy|rickets|balanced diet|diet|leaf\M|leaves\M|fats?\M)'),
  ('Biology', 'Feeding Mechanism / Digestive System', 13, '\m(digest|stomach|intestin|saliva|bile|liver|teeth|tooth|dentition|feeding|mouthpart|mouth\M)'),
  ('Biology', 'Transport System And Mechanism', 14, '\m(blood|circulat|heart|artery|arteries|vein|capillar|lymph|plasma|haemoglobin|hemoglobin|red cell|white cell|platelet|clotting|xylem|phloem|translocation|transpiration|pulse|rhesus)'),
  ('Biology', 'Gaseous Exchange / Respiratory System', 15, '\m(respir|breath|lung|gill|spiracle|trachea|alveol|anaerobic|aerobic|atp\M|glycolysis|krebs|gaseous exchange|diaphragm|intercostal|oxygen debt|stomata|stoma\M|ribs?\M)'),
  ('Biology', 'Sexual Reproduction: System / Behaviours', 16, '\m(reproduc|fertili|gamete|ovum|sperm|zygote|embryo|placenta|menstru|pregnan|puberty|testis|ovary|uterus|gestation|lactation|contracepti|sexual|courtship|mating|stamen|carpel|sepal|petal|flower|pollinat|pollen|binary fission|budding|vegetative|propagation|regenerat)'),
  ('Biology', 'Development Of New Organisms / Fruits', 17, '\m(germinat|seed\M|seeds\M|fruit|dispersal|metamorphosis|larva|pupa|growth|spore|ovule|dormancy)'),
  ('Biology', 'Regulation Of The Internal Environment', 18, '\m(homeostasis|osmoregulat|thermoregulat|body temperature|blood sugar|insulin|glucose level|antidiuretic|hypothalamus)'),
  ('Biology', 'Nervous Coordination', 19, '\m(nerv|neuron|brain|spinal|reflex|hormone|endocrine|gland|thyroid|adrenaline|pituitary|stimul|tropism|auxin|coordination|behaviou?r)'),
  ('Biology', 'Sensory Receptors And Organs', 20, '\m(eye\M|ear\M|sense organ|retina|taste|smell|vision|auditory|receptor|cochlea|pupil)'),
  ('Biology', 'Variations / Adaptation For Survival / Evolution', 21, '\m(variation|evolution|natural selection|darwin|lamarck|fossil|adaptation|observable features|survival of the fittest|speciation)'),
  ('Biology', 'Genetics: The Science Of Heredity', 22, '\m(genetic|heredit|gene\M|genes\M|allele|dominant|recessive|genotype|phenotype|dna\M|rna\M|mendel|monohybrid|dihybrid|haemophilia|sickle|hybrid|trait|mutation|linkage|sex.linked)'),
  ('Biology', 'Excretory Systems And Mechanisms', 23, '\m(excret|kidney|nephron|urine|urea\M|skin\M|sweat|bladder|ureter)'),
  ('Biology', 'Supporting Systems And Mechanisms', 24, '\m(skeleton|bone|muscle|joint|cartilage|ligament|tendon|locomotion|vertebra|skull|antagonistic|hydrostatic|exoskeleton|femur|humerus|pelvic|pectoral)');
commit;
