// Pure launcher search providers for the QML shell (Qt 6).
// No imports, no .pragma, no Qt objects, no Node/DOM globals, no network,
// no filesystem, no OS access, no timers, no randomness and no dynamic code:
// every function only transforms the query and the plain data passed in.
//
// Usage from QML:   import "SearchProviders.js" as SearchProviders
//                   SearchProviders.search(query, options)
//
// Result shape (plain object):
//   { id, name, subtitle, symbol, kind, text, entry?, favorite? }
//   kind: "app" | "action" | "window" | "copy" | "web"
//   - app/action/window keep the original id from options. entry is attached
//     when the source item carries one. text is "".
//   - copy: text is the copyable payload (emoji glyph, calculation result,
//     unit conversion, number in another base, color in another format).
//   - web: text is the fixed https URL; nothing is requested by this file.
//   - favorite is true when the item is listed in options.favorites; its
//     subtitle also receives a "Favorito"/"Favorite" suffix.
//   symbol is always a Material Symbols ligature name (never a path or glyph,
//   except copy results whose text holds the emoji character itself).
//
// Options (all optional, never mutated):
//   apps, actions : list of { id, name, entry?, symbol?, ... }. apps follow the
//                   DesktopProfile.apps format; actions may also carry
//                   subtitle/detail/description/hint/keywords.
//   windows       : list of { id, title, appId, name }.
//   favorites     : list of ids, or of objects with { id, entry? }.
//   solve         : function(text) -> string | number (for example Calculate.solve).
//   english       : true -> English labels/subtitles, false (default) -> Portuguese.
//   web           : "off" (default) | "duckduckgo" | "google" | "brave".
//   emoji         : enable emoji search (default true).
//   calculations  : enable options.solve (default true).
//   conversions   : enable local units, number bases and colors (default true).
//   commands      : enable action prefix and actions in global search (default true).
//   fuzzy         : enable subsequence/typo matching (default true).
//   limit         : max results, default 80, clamped to 0..500.
//   emojis        : optional extra emoji entries merged with the built-in PT/EN
//                   index; an entry with the same glyph replaces the built-in.
//                   Accepted shape (fields are optional except the glyph):
//                   { char, name, pt?, en?, keywords?, ptKeywords?,
//                     enKeywords?, shortcodes?, category? }
//                   - char: emoji string (also accepts emoji/symbol/glyph/text).
//                   - name: English label (also en/enName/english); pt: Portuguese
//                     label (ptName/portuguese), falling back to name.
//                   - keywords: string or list applied to both languages;
//                     ptKeywords/enKeywords add language-specific terms.
//                   - shortcodes: string or list for exact ":shortcode" matches.
//                   - category: a built-in category id (smileys, people, hearts,
//                     animals, nature, food, activity, travel, objects, symbols,
//                     flags) or a literal subtitle label.
//
// Query rules:
//   "" / whitespace     -> apps only, in the given order (favorites marked).
//   "> term"            -> actions only; ">" alone lists all actions.
//   ": term"            -> actions only; ":" alone lists all actions.
//   ":term" / ":term:"  -> emojis when any emoji matches; otherwise actions
//                          (":term:" without an emoji match yields nothing).
//   "<emoji glyph>"     -> that emoji as a copy result (also works as ":<glyph>").
//   "10 km em mi"       -> local unit conversion (to/in/em/para/as/into/->/=>/→/>).
//   "2+2"               -> options.solve output as a copy result.
//   "255", "0xff"       -> number base conversions; "255 to hex" picks one base.
//   "#ff8800", "rgb(...)", "hsl(...)" -> color format conversions.
//   anything else       -> ranked apps, actions, windows, emojis; the web row
//                          (when opted in) is appended only if a slot remains.
//
// Limits: queries are capped at 512 chars, lists at 20000 items, names at 160
// chars and subtitles at 100 chars. Unit conversions are offline and exact to
// 6 significant digits; currency, live rates and arbitrary code are not done.

var DEFAULT_LIMIT = 80;
var MAX_LIMIT = 500;
var MAX_QUERY = 512;
var MAX_NAME = 160;
var MAX_SUBTITLE = 100;
var MAX_LIST = 20000;
var MAX_FIELD = 4000;
var MAX_SAFE = 9007199254740991;
var GLOBAL_EMOJI_MIN = 520;
var GLOBAL_EMOJI_CAP = 6;

var WEB_PROVIDERS = {
    duckduckgo: { id: "duckduckgo", label: "DuckDuckGo", host: "duckduckgo.com", prefix: "https://duckduckgo.com/?q=" },
    google: { id: "google", label: "Google", host: "www.google.com", prefix: "https://www.google.com/search?q=" },
    brave: { id: "brave", label: "Brave", host: "search.brave.com", prefix: "https://search.brave.com/search?q=" }
};

var LABELS = {
    app: { pt: "Aplicativo", en: "Application" },
    action: { pt: "Ação", en: "Action" },
    window: { pt: "Janela aberta", en: "Open window" },
    windowName: { pt: "Janela", en: "Window" },
    favorite: { pt: "Favorito", en: "Favorite" },
    calc: { pt: "Cálculo", en: "Calculation" },
    conversion: { pt: "Conversão", en: "Conversion" },
    color: { pt: "Cor", en: "Color" },
    searchWeb: { pt: "Pesquisa na web", en: "Web search" },
    emoji: { pt: "Emoji", en: "Emoji" }
};

var BASE_LABELS = {
    dec: { pt: "Decimal", en: "Decimal" },
    hex: { pt: "Hexadecimal", en: "Hexadecimal" },
    bin: { pt: "Binário", en: "Binary" },
    oct: { pt: "Octal", en: "Octal" }
};

var EMOJI_CATEGORIES = {
    smileys: { pt: "Carinhas e emoções", en: "Smileys & emotions" },
    people: { pt: "Pessoas e gestos", en: "People & gestures" },
    hearts: { pt: "Corações", en: "Hearts" },
    animals: { pt: "Animais", en: "Animals" },
    nature: { pt: "Natureza", en: "Nature & weather" },
    food: { pt: "Comidas e bebidas", en: "Food & drink" },
    activity: { pt: "Atividades e esportes", en: "Activities & sports" },
    travel: { pt: "Viagem e lugares", en: "Travel & places" },
    objects: { pt: "Objetos e ferramentas", en: "Objects & tools" },
    symbols: { pt: "Símbolos", en: "Symbols" },
    flags: { pt: "Bandeiras", en: "Flags" }
};

// [glyph, "english name|keywords", "nome em português|palavras-chave", "shortcodes", category]
var EMOJI_DATA = [
    // Smileys & emotions
    ["😀", "grinning face|grin|smile|happy|joy|cheerful", "rosto sorridente|sorriso|feliz|alegre|contente|animado", "grinning,grin,smile", "smileys"],
    ["😃", "grinning face with big eyes|happy|joy|excited|smile", "sorriso com olhos grandes|feliz|animado|contente|alegria", "smiley,happy", "smileys"],
    ["😄", "grinning face with smiling eyes|laugh|happy|joy|smile|amused", "sorriso com olhos felizes|risada|rir|alegre|feliz|divertido", "smile,laughing", "smileys"],
    ["😁", "beaming face with smiling eyes|grin|happy|proud|teeth", "sorriso radiante|sorrisão|feliz|orgulhoso|dentes", "grin,beaming", "smileys"],
    ["😂", "face with tears of joy|laugh|lol|funny|crying|joy|haha", "rosto com lágrimas de alegria|rir|chorar de rir|engraçado|risada|alegria|rindo", "joy,laugh,lol,tears", "smileys"],
    ["🤣", "rolling on the floor laughing|rofl|lol|laugh|funny|crying", "rolando de rir|morrendo de rir|gargalhada|engraçado|rindo muito", "rofl,rolling,lmao", "smileys"],
    ["😊", "smiling face with smiling eyes|happy|warm|kind|content|blush", "rosto sorridente com olhos felizes|feliz|gentil|carinhoso|tranquilo|tímido", "blush,happy,smiling_face", "smileys"],
    ["😇", "smiling face with halo|angel|innocent|good|heaven", "rosto sorridente com auréola|anjo|inocente|bonzinho|santo", "angel,halo,innocent", "smileys"],
    ["🙂", "slightly smiling face|smile|okay|fine", "rosto levemente sorridente|sorriso|tudo bem|ok", "slight_smile,smile", "smileys"],
    ["🙃", "upside-down face|sarcasm|irony|silly", "rosto de cabeça para baixo|ironia|sarcasmo|bobo", "upside_down,flipped", "smileys"],
    ["😉", "winking face|wink|joke|flirt|silly", "rosto piscando|piscada|brincadeira|paquera|flerte", "wink,flirt", "smileys"],
    ["😍", "smiling face with heart-eyes|love|crush|adore|hearts|in love", "rosto sorridente com olhos de coração|amor|apaixonado|adoro|encantado|apaixonada", "heart_eyes,love,crush", "smileys"],
    ["😘", "face blowing a kiss|kiss|love|affection|goodbye", "rosto mandando beijo|beijo|amor|carinho|tchau", "kiss,blowing_kiss", "smileys"],
    ["😋", "face savoring food|yummy|delicious|tasty|tongue", "rosto saboreando comida|delicioso|gostoso|saboroso|hummm", "yummy,savoring,tongue", "smileys"],
    ["😎", "smiling face with sunglasses|cool|chill|awesome|sun", "rosto sorridente com óculos de sol|descolado|legal|tranquilo|estiloso|óculos", "sunglasses,cool,awesome", "smileys"],
    ["🤩", "star-struck|star|excited|amazed|wow|fan", "rosto com estrelas nos olhos|maravilhado|animado|uau|fã|encantado", "star_struck,starstruck,excited", "smileys"],
    ["🥳", "partying face|party|celebrate|birthday|fun|hat", "rosto de festa|festa|comemorar|aniversário|diversão|confete", "partying,party_face,celebrate", "smileys"],
    ["😏", "smirking face|smirk|sly|smug", "rosto com sorriso malicioso|malicioso|irônico|de lado|sarcástico", "smirk,smirking", "smileys"],
    ["😒", "unamused face|annoyed|bored|unimpressed|meh", "rosto descontente|irritado|entediado|sem graça|tanto faz", "unamused,meh", "smileys"],
    ["😞", "disappointed face|sad|let down|sorry", "rosto decepcionado|triste|decepcionado|chateado|desapontado", "disappointed,sad", "smileys"],
    ["😢", "crying face|sad|tear|cry|rain", "rosto chorando|triste|choro|lágrima|crying", "cry,sad,tear", "smileys"],
    ["😭", "loudly crying face|sob|cry|sad|weeping|bawl", "rosto chorando alto|chorando muito|tristeza|soluçar|choro", "sob,crying,loudly_crying", "smileys"],
    ["😤", "face with steam from nose|angry|frustrated|huff|triumph", "rosto soltando fumaça|bravo|irritado|frustrado|bufando", "huff,angry,triumph", "smileys"],
    ["😡", "enraged face|angry|mad|furious|rage|red", "rosto furioso|com raiva|furioso|bravo|irritado|ódio", "rage,angry,mad", "smileys"],
    ["🤬", "face with symbols on mouth|cursing|swearing|angry|profanity", "rosto com símbolos na boca|palavrão|xingando|bravo|raiva", "cursing,swearing,angry", "smileys"],
    ["😱", "face screaming in fear|shock|scared|fear|panic|scream", "rosto gritando de medo|pânico|susto|medo|choque|grito", "scream,fear,panic", "smileys"],
    ["😳", "flushed face|embarrassed|shy|blushing|red", "rosto corado|envergonhado|tímido|sem graça|corado", "flushed,embarrassed,blush", "smileys"],
    ["🥺", "pleading face|please|puppy eyes|sad|cute", "rosto implorando|por favor|carente|olhos de cachorrinho|fofo", "pleading,please,puppy_eyes", "smileys"],
    ["🤔", "thinking face|think|hmm|ponder|doubt|wonder", "rosto pensativo|pensando|dúvida|hmm|refletindo", "thinking,think,hmm", "smileys"],
    ["🤨", "face with raised eyebrow|suspicious|skeptical|doubt|distrust", "rosto com sobrancelha levantada|desconfiado|cético|dúvida|suspeita", "raised_eyebrow,suspicious", "smileys"],
    ["🙄", "face with rolling eyes|eye roll|annoyed|whatever|sarcasm", "rosto revirando os olhos|revirar os olhos|irritado|tanto faz|olhos", "rolling_eyes,eyeroll", "smileys"],
    ["😴", "sleeping face|sleep|tired|zzz|bed", "rosto dormindo|sono|cansado|dormir|soneca", "sleeping,sleep,zzz", "smileys"],
    ["🤯", "exploding head|mind blown|wow|shocked|explosion", "cabeça explodindo|mente explodida|uau|choque|explosão", "exploding_head,mindblown", "smileys"],
    ["🫠", "melting face|melting|embarrassed|hot|dread", "rosto derretendo|derretendo|calor|vergonha|constrangido", "melting,melting_face", "smileys"],
    ["🥹", "face holding back tears|touched|emotional|grateful|tears", "rosto segurando as lágrimas|emocionado|comovido|gratidão|lágrimas", "holding_back_tears,touched", "smileys"],
    ["😬", "grimacing face|awkward|nervous|yikes|teeth", "rosto fazendo careta|desconfortável|nervoso|careta|constrangido", "grimacing,awkward", "smileys"],
    ["🤗", "hugging face|hug|embrace|support|affection", "rosto abraçando|abraço|carinho|acolhimento|afeto", "hugging,hug,embrace", "smileys"],
    ["🤫", "shushing face|quiet|secret|shh|silence", "rosto fazendo sinal de silêncio|silêncio|segredo|shh|segredo", "shushing,quiet,shh", "smileys"],
    ["🫡", "saluting face|salute|respect|yes sir|ok", "rosto fazendo continência|continência|respeito|sim senhor|ordem", "saluting,salute", "smileys"],
    ["🫣", "face with peeking eye|peek|shy|scared|see", "rosto espiando|espiar|tímido|medo|olhando", "peeking,face_with_peeking_eye", "smileys"],
    ["🥴", "woozy face|drunk|dizzy|tipsy|confused", "rosto tonto|tonto|bêbado|confuso|zonzo", "woozy,tipsy", "smileys"],
    ["😵", "dizzy face|dead|knocked out|dizzy|dizzy eyes", "rosto tonto com olhos em x|nocaute|tonto|morto|desmaiado", "dizzy_face,knocked_out", "smileys"],
    ["🤢", "nauseated face|sick|nausea|gross|vomit", "rosto enjoado|náusea|enjoo|doente|nojo", "nauseated,sick", "smileys"],
    ["🤮", "face vomiting|vomit|sick|puke|gross", "rosto vomitando|vômito|vomitar|doente|nojo", "vomiting,vomit", "smileys"],
    ["🤒", "face with thermometer|sick|fever|ill|thermometer", "rosto com termômetro|doente|febre|gripado|termômetro", "thermometer,sick,fever", "smileys"],
    ["🤕", "face with head-bandage|hurt|injured|bandage|accident", "rosto com atadura na cabeça|machucado|ferido|curativo|acidente", "head_bandage,hurt", "smileys"],
    ["👻", "ghost|spooky|halloween|boo|boo", "fantasma|assombração|halloween|susto|espírito", "ghost,boo", "smileys"],
    ["👽", "alien|ufo|extraterrestrial|space|mars", "alienígena|et|extraterrestre|espaço|marciano", "alien,ufo,extraterrestrial", "smileys"],
    ["🤖", "robot|bot|ai|machine|android", "robô|bot|inteligência artificial|máquina|androide", "robot,bot", "smileys"],
    ["💩", "pile of poo|poop|crap|funny|shit|turd", "cocô|merda|bosta|piada|fezes", "poop,hankey,pile_of_poo", "smileys"],
    ["💀", "skull|dead|skeleton|dying|danger|rip", "caveira|morto|esqueleto|morri de rir|perigo|crânio", "skull,dead,skeleton", "smileys"],
    ["🤡", "clown face|clown|circus|funny|joker", "rosto de palhaço|palhaço|circo|engraçado|piada", "clown,clown_face", "smileys"],
    ["🥶", "cold face|freezing|cold|ice|frozen", "rosto congelando|frio|gelado|congelado|inverno", "cold_face,freezing", "smileys"],
    ["🥵", "hot face|hot|sweating|heat|summer", "rosto com calor|calor|suando|quente|verão", "hot_face,hot", "smileys"],

    // People & gestures
    ["👋", "waving hand|hello|hi|bye|wave|greeting", "mão acenando|oi|olá|tchau|aceno|saudação", "wave,hello,hi,bye", "people"],
    ["🤚", "raised back of hand|stop|hand|back", "dorso da mão levantada|pare|mão|costas", "raised_back_of_hand", "people"],
    ["✋", "raised hand|stop|high five|hand|five", "mão levantada|pare|tchau|mão|cinco", "hand,raised_hand,stop", "people"],
    ["👌", "ok hand|ok|perfect|good|fine|okay", "mão fazendo ok|ok|perfeito|beleza|tudo certo", "ok_hand,ok", "people"],
    ["🤌", "pinched fingers|italian|chef kiss|perfect|what", "dedos em pinça|perfeito|beijo de chef|italiano|que é isso", "pinched_fingers", "people"],
    ["✌️", "victory hand|peace|victory|two|yeah", "mão em v de vitória|paz|vitória|dois|tudo certo", "victory,peace,v", "people"],
    ["🤞", "crossed fingers|luck|hope|fingers crossed|wish", "dedos cruzados|boa sorte|esperança|torcida|desejo", "crossed_fingers,luck", "people"],
    ["🤟", "love-you gesture|love|rock|sign|ily", "gesto de te amo|te amo|rock|amor|libra", "love_you,ily", "people"],
    ["🤘", "sign of the horns|rock|metal|horns|music", "gesto do rock|rock|metal|chifres|música", "rock_on,horns,metal", "people"],
    ["👉", "backhand index pointing right|right|this|point|finger", "dedo apontando para a direita|apontar|direita|isso|dedo", "point_right", "people"],
    ["👈", "backhand index pointing left|left|point|finger", "dedo apontando para a esquerda|apontar|esquerda|dedo", "point_left", "people"],
    ["👆", "backhand index pointing up|up|point|finger", "dedo apontando para cima|apontar|cima|dedo", "point_up,point_up_2", "people"],
    ["👇", "backhand index pointing down|down|point|finger", "dedo apontando para baixo|apontar|baixo|dedo", "point_down", "people"],
    ["👍", "thumbs up|like|approve|good|yes|ok|joinha", "polegar para cima|joinha|curtir|gostei|positivo|certo|aprovado", "thumbsup,thumbs_up,+1,like", "people"],
    ["👎", "thumbs down|dislike|no|bad|nope", "polegar para baixo|não curti|negativo|ruim|reprovado", "thumbsdown,thumbs_down,-1", "people"],
    ["👏", "clapping hands|applause|bravo|clap|congrats", "palmas|aplausos|parabéns|bravo|clap", "clap,applause", "people"],
    ["🙌", "raising hands|hooray|celebrate|yay|praise", "mãos para cima|viva|comemoração|oba|celebrar", "raised_hands,hooray", "people"],
    ["🙏", "folded hands|please|thanks|pray|gratitude|amen", "mãos em oração|por favor|obrigado|oração|gratidão|amém", "pray,thanks,please,folded_hands", "people"],
    ["💪", "flexed biceps|strong|muscle|power|gym|biceps", "braço flexionado|força|músculo|forte|academia|braço", "muscle,strong,flexed_biceps", "people"],
    ["🫶", "heart hands|love|heart|care|appreciation", "mãos formando coração|amor|carinho|mãos|gratidão", "heart_hands", "people"],
    ["🤝", "handshake|deal|agreement|partnership|hello", "aperto de mãos|acordo|parceria|combinado|trato", "handshake,deal", "people"],
    ["🙋", "person raising hand|question|volunteer|here|me", "pessoa levantando a mão|pergunta|voluntário|presente|eu", "raising_hand", "people"],
    ["🙆", "person gesturing ok|ok|exercise|stretch", "pessoa fazendo sinal de ok|ok|certo|alongamento", "ok_person,person_gesturing_ok", "people"],
    ["🙅", "person gesturing no|no|stop|forbidden|denied", "pessoa fazendo sinal de não|não|pare|proibido|negado", "no_good,person_gesturing_no", "people"],
    ["🤷", "person shrugging|shrug|dunno|whatever|idk", "pessoa dando de ombros|não sei|tanto faz|ombros|sei lá", "shrug,shrugging", "people"],
    ["🤦", "person facepalming|facepalm|duh|mistake|disbelief", "pessoa com a mão no rosto|vergonha alheia|facepalm|erro|burrice", "facepalm,person_facepalming", "people"],
    ["🧑‍💻", "technologist|developer|programmer|coder|computer|tech", "pessoa programadora|programador|programadora|desenvolvedor|tecnologia|computador", "technologist,developer,coder,programmer", "people"],
    ["👨‍🍳", "cook|chef|cooking|kitchen|food", "cozinheiro|chef|cozinha|cozinhar|comida", "cook,chef", "people"],
    ["🕵️", "detective|spy|investigate|secret|sleuth", "detetive|investigar|espião|mistério|investigador", "detective,spy", "people"],
    ["🦸", "superhero|hero|superpower|save|good", "super-herói|herói|superpoder|salvar|heroína", "superhero,hero", "people"],
    ["🦹", "supervillain|villain|bad|criminal|evil", "supervilão|vilão|criminoso|mau|malvado", "supervillain,villain", "people"],
    ["🧙", "mage|wizard|magic|sorcerer|witch", "mago|magia|feiticeiro|bruxo|mágico", "mage,wizard,sorcerer", "people"],
    ["🧛", "vampire|dracula|halloween|undead", "vampiro|drácula|halloween|morto-vivo", "vampire,dracula", "people"],
    ["🧜", "merperson|mermaid|merman|sea", "sereia|sereio|mar|sereia", "merperson,mermaid", "people"],
    ["🧚", "fairy|fairy tale|magic|pixie", "fada|conto de fadas|magia|fadinha", "fairy", "people"],
    ["🧞", "genie|lamp|wish|magic", "gênio|lâmpada|desejo|magia", "genie", "people"],
    ["🥷", "ninja|stealth|fighter|japanese", "ninja|furtivo|guerreiro|japonês", "ninja", "people"],
    ["👑", "crown|king|queen|royal|princess", "coroa|rei|rainha|realeza|princesa", "crown,king,queen", "people"],
    ["🎓", "graduation cap|graduation|student|school|college|degree", "chapéu de formatura|formatura|estudante|faculdade|diploma", "graduation,graduation_cap,education", "people"],
    ["👶", "baby|infant|newborn|child", "bebê|neném|criança|recém-nascido", "baby,infant", "people"],
    ["👦", "boy|child|kid", "menino|garoto|criança", "boy,child", "people"],
    ["👧", "girl|child|kid", "menina|garota|criança", "girl,child", "people"],
    ["🧑", "person|adult|human|user", "pessoa|adulto|humano|usuário", "person,adult", "people"],
    ["👴", "old man|grandpa|elderly|man", "idoso|vovô|senhor|homem velho", "older_man,old_man", "people"],
    ["👵", "old woman|grandma|elderly|woman", "idosa|vovó|senhora|mulher velha", "older_woman,old_woman", "people"],
    ["🧓", "older person|elderly|senior|adult", "pessoa idosa|idoso|idoso|terceira idade", "older_person,elderly", "people"],
    ["👮", "police officer|police|cop|officer|law", "policial|polícia|agente|segurança", "police_officer,cop,police", "people"],
    ["🧑‍🚒", "firefighter|fire|rescue|emergency", "bombeiro|bombeira|fogo|resgate|emergência", "firefighter,fireman", "people"],
    ["🧑‍✈️", "pilot|pilot|aviation|fly", "piloto|aviação|voar|avião", "pilot,aviator", "people"],
    ["🧑‍🎤", "singer|singer|music|rock|star", "cantor|cantora|cantor|música|rock", "singer,rockstar", "people"],
    ["🧑‍🎨", "artist|painter|creative|palette", "artista|pintor|pintora|criativo|paleta", "artist,painter", "people"],
    ["🧑‍🔬", "scientist|lab|research|science|physicist", "cientista|cientista|laboratório|pesquisa|ciência", "scientist,lab", "people"],
    ["🧑‍🏫", "teacher|professor|school|class", "professor|professora|professor|escola|aula", "teacher,professor", "people"],
    ["🧑‍⚕️", "health worker|doctor|nurse|medic|health", "profissional de saúde|médico|médica|enfermeiro|doutor|saúde", "health_worker,doctor,nurse", "people"],
    ["🧑‍🌾", "farmer|farm|agriculture|gardener", "agricultor|fazendeiro|fazenda|agricultura|plantador", "farmer,farmer", "people"],
    ["🧑‍🔧", "mechanic|repair|electrician|plumber|fix", "mecânico|mecânica|conserto|reparo|técnico", "mechanic,repair", "people"],
    ["🫂", "people hugging|hug|comfort|support|embrace", "pessoas se abraçando|abraço|apoio|carinho|conforto", "people_hugging,hug", "people"],
    ["👀", "eyes|look|see|watch|attention|eyes", "olhos|olhar|ver|atenção|olhando", "eyes,look", "people"],
    ["👁️", "eye|see|view|vision|watch", "olho|ver|visão|olhar|observar", "eye,see", "people"],
    ["👂", "ear|hear|listen|sound", "orelha|ouvido|ouvir|escutar|escuta", "ear,hear,listen", "people"],
    ["👃", "nose|smell|sniff|scent", "nariz|cheirar|olfato|aroma", "nose,smell", "people"],
    ["👄", "mouth|lips|speak|kiss", "boca|lábios|falar|beijo", "mouth,lips", "people"],
    ["🧠", "brain|mind|think|smart|intelligence", "cérebro|mente|pensar|inteligente|inteligência", "brain,mind", "people"],
    ["🦷", "tooth|teeth|dentist|dental", "dente|dentes|dentista|odontologia", "tooth,teeth", "people"],
    ["👣", "footprints|steps|walk|feet|trail", "pegadas|passos|caminhar|pés|trilha", "footprints,steps", "people"],

    // Hearts
    ["❤️", "red heart|love|heart|valentine|affection|red", "coração vermelho|amor|coração|paixão|curtir|afeto", "heart,red_heart,love", "hearts"],
    ["🧡", "orange heart|orange|love|heart", "coração laranja|amor|coração laranja|afeto", "orange_heart", "hearts"],
    ["💛", "yellow heart|yellow|love|friend|friendship", "coração amarelo|amizade|amor|coração amarelo|carinho", "yellow_heart", "hearts"],
    ["💚", "green heart|green|love|nature|health", "coração verde|natureza|amor|saúde|coração verde", "green_heart", "hearts"],
    ["💙", "blue heart|blue|love|trust|calm", "coração azul|confiança|calma|amor|coração azul", "blue_heart", "hearts"],
    ["💜", "purple heart|purple|love|empathy|care", "coração roxo|empatia|amor|carinho|coração roxo", "purple_heart", "hearts"],
    ["🖤", "black heart|black|dark|love|goth", "coração preto|luto|trevas|amor|coração preto", "black_heart", "hearts"],
    ["🤍", "white heart|white|pure|love|peace", "coração branco|pureza|paz|amor|coração branco", "white_heart", "hearts"],
    ["🤎", "brown heart|brown|love|heart", "coração marrom|amor|coração marrom|afeto", "brown_heart", "hearts"],
    ["💔", "broken heart|heartbreak|sad|breakup|heartbroken", "coração partido|término|tristeza|decepção amorosa|coração quebrado", "broken_heart,heartbreak", "hearts"],
    ["❣️", "heart exclamation|love|punctuation|exclamation", "coração de exclamação|amor|exclamação|coração", "heart_exclamation,heavy_heart_exclamation", "hearts"],
    ["💕", "two hearts|love|romance|couple|affection", "dois corações|amor|romance|casal|carinho", "two_hearts", "hearts"],
    ["💖", "sparkling heart|love|sparkle|shiny|excited", "coração brilhante|amor|brilho|encanto|brilhante", "sparkling_heart", "hearts"],
    ["💗", "growing heart|love|growing|care|heart", "coração crescendo|amor|carinho|coração maior|crescendo", "growing_heart,heartpulse", "hearts"],
    ["💘", "heart with arrow|cupid|love|crush|arrow", "coração com flecha|cupido|paixão|flechada|amor", "cupid,heart_with_arrow", "hearts"],
    ["💝", "heart with ribbon|gift|love|present|ribbon", "coração com laço|presente|mimo|amor|laço", "gift_heart,heart_with_ribbon", "hearts"],
    ["💞", "revolving hearts|love|couple|romance|revolving", "corações girando|romance|apaixonados|amor|giro", "revolving_hearts", "hearts"],
    ["💋", "kiss mark|kiss|lips|lipstick|romance", "marca de beijo|beijo|batom|lábios|romance", "kiss,kiss_mark,lips", "hearts"],
    ["🫀", "anatomical heart|heart|organ|health|beat", "coração anatômico|órgão|saúde|batimento|coração", "anatomical_heart", "hearts"],
    ["💌", "love letter|letter|love|mail|valentine", "carta de amor|carta|amor|correio|bilhete", "love_letter,letter", "hearts"],

    // Animals
    ["🐶", "dog face|dog|puppy|pet|doggy", "rosto de cachorro|cachorro|cão|pet|filhote", "dog,puppy,dog_face", "animals"],
    ["🐱", "cat face|cat|kitten|pet|kitty", "rosto de gato|gato|gata|felino|pet|gatinho", "cat,kitten,cat_face", "animals"],
    ["🐭", "mouse face|mouse|rat|rodent", "rosto de camundongo|rato|camundongo|mouse|roedor", "mouse,mouse_face", "animals"],
    ["🐹", "hamster|hamster|pet|rodent", "hamster|hamster|roedor|pet", "hamster", "animals"],
    ["🐰", "rabbit face|rabbit|bunny|easter|pet", "rosto de coelho|coelho|coelhinho|páscoa|pet", "rabbit,bunny,rabbit_face", "animals"],
    ["🦊", "fox|fox|clever|cunning|sly", "raposa|raposa|esperto|astuto|matreiro", "fox", "animals"],
    ["🐻", "bear|bear|grizzly|strong|cute", "urso|urso|fofo|forte|pelúcia", "bear", "animals"],
    ["🐼", "panda|panda|bamboo|bear|china", "panda|panda|bambu|urso panda|chinês", "panda,panda_face", "animals"],
    ["🐨", "koala|koala|australia|bear", "coala|coala|austrália|fofo", "koala", "animals"],
    ["🐯", "tiger face|tiger|wild|cub|animal", "rosto de tigre|tigre|feroz|selvagem|listrado", "tiger,tiger_face", "animals"],
    ["🦁", "lion|lion|king|brave|courage", "leão|leão|rei|coragem|valente", "lion", "animals"],
    ["🐮", "cow face|cow|cattle|milk|moo", "rosto de vaca|vaca|boi|leite|mugir", "cow,cow_face", "animals"],
    ["🐷", "pig face|pig|oink|pork|piggy", "rosto de porco|porco|porquinho|bacon|cochicho", "pig,pig_face", "animals"],
    ["🐸", "frog|frog|toad|ribbit|sapo", "sapo|sapo|rã|coaxar|anfíbio", "frog", "animals"],
    ["🐵", "monkey face|monkey|ape|naughty|chimp", "rosto de macaco|macaco|bugio|macaca|símio", "monkey,monkey_face", "animals"],
    ["🐔", "chicken|chicken|hen|rooster|poultry", "galinha|galinha|frango|galo|ave", "chicken,hen", "animals"],
    ["🐧", "penguin|penguin|cold|linux|bird", "pinguim|pinguim|frio|linux|ave", "penguin", "animals"],
    ["🐦", "bird|bird|tweet|fly|wing", "pássaro|pássaro|ave|passarinho|voar", "bird,tweet", "animals"],
    ["🦄", "unicorn|unicorn|magic|fantasy|myth", "unicórnio|unicórnio|magia|fantasia|mito", "unicorn", "animals"],
    ["🐝", "honeybee|bee|honey|insect|buzz", "abelha|abelha|mel|inseto|zumbido", "bee,honeybee", "animals"],
    ["🦋", "butterfly|butterfly|transform|nature|insect", "borboleta|borboleta|metamorfose|natureza|inseto", "butterfly", "animals"],
    ["🐢", "turtle|turtle|slow|tortoise|shell", "tartaruga|tartaruga|lento|casco|jabuti", "turtle,tortoise", "animals"],
    ["🐍", "snake|snake|serpent|python|venom", "cobra|cobra|serpente|píton|veneno", "snake,serpent", "animals"],
    ["🐙", "octopus|octopus|sea|tentacle|kraken", "polvo|polvo|mar|tentáculo|polvinho", "octopus", "animals"],
    ["🦀", "crab|crab|sea|cancer|shellfish", "caranguejo|caranguejo|mar|câncer|crustáceo", "crab", "animals"],
    ["🐬", "dolphin|dolphin|sea|swim|ocean", "golfinho|golfinho|mar|nadar|oceano", "dolphin", "animals"],
    ["🐳", "spouting whale|whale|sea|ocean|big", "baleia|baleia|mar|oceano|grande", "whale,spouting_whale", "animals"],
    ["🦈", "shark|shark|jaws|sea|danger", "tubarão|tubarão|mar|perigo|fera", "shark", "animals"],
    ["🐊", "crocodile|crocodile|alligator|reptile|swamp", "jacaré|jacaré|crocodilo|réptil|pântano", "crocodile,alligator", "animals"],
    ["🐘", "elephant|elephant|big|memory|trunk", "elefante|elefante|grande|memória|tromba", "elephant", "animals"],
    ["🦒", "giraffe|giraffe|tall|africa|neck", "girafa|girafa|alta|áfrica|pescoço", "giraffe", "animals"],
    ["🐺", "wolf|wolf|howl|pack|wild", "lobo|lobo|uivo|matilha|selvagem", "wolf", "animals"],
    ["🐴", "horse face|horse|pony|ride|stallion", "rosto de cavalo|cavalo|égua|potro|cavalgar", "horse,horse_face", "animals"],
    ["🐑", "ewe|sheep|lamb|wool|flock", "ovelha|ovelha|carneiro|cordeiro|lã", "sheep,ewe", "animals"],
    ["🦉", "owl|owl|wise|night|bird", "coruja|coruja|sábio|noite|ave", "owl", "animals"],
    ["🐌", "snail|snail|slow|shell|slug", "caracol|caracol|lento|concha|lesma", "snail", "animals"],
    ["🕷️", "spider|spider|web|halloween|arachnid", "aranha|aranha|teia|halloween|aracnídeo", "spider", "animals"],
    ["🦇", "bat|bat|vampire|night|halloween", "morcego|morcego|vampiro|noite|halloween", "bat", "animals"],
    ["🐋", "whale|whale|sea|humpback|ocean", "baleia|baleia|mar|jubarte|oceano", "whale2,whale", "animals"],
    ["🦕", "sauropod|dinosaur|dino|brontosaurus|prehistoric", "saurópode|dinossauro|dino|brontossauro|pré-histórico", "sauropod,dinosaur,dino", "animals"],
    ["🦖", "t-rex|dinosaur|dino|tyrannosaurus|rex", "t-rex|dinossauro|dino|tiranossauro|rex", "t-rex,trex,tyrannosaurus", "animals"],
    ["🐾", "paw prints|paw|prints|pet|dog|cat", "pegadas de patas|patinha|pegadas|pet|cachorro|gato", "feet,paw_prints,paw", "animals"],

    // Nature & weather
    ["🌸", "cherry blossom|flower|spring|pink|sakura|blossom", "flor de cerejeira|flor|primavera|rosa|sakura|cerejeira", "cherry_blossom,flower,sakura", "nature"],
    ["🌹", "rose|rose|flower|love|romance|red", "rosa|rosa|flor|amor|romance|vermelha", "rose,flower", "nature"],
    ["🌻", "sunflower|sunflower|flower|sun|yellow", "girassol|girassol|flor|sol|amarelo", "sunflower", "nature"],
    ["🌷", "tulip|tulip|flower|spring|bloom", "tulipa|tulipa|flor|primavera|florir", "tulip,flower", "nature"],
    ["🌼", "blossom|flower|daisy|spring|bloom", "flor|flor|margarida|primavera|desabrochar", "blossom,daisy", "nature"],
    ["🪷", "lotus|flower|zen|peace|purity", "lótus|lótus|flor|zen|paz|pureza", "lotus", "nature"],
    ["🌵", "cactus|cactus|desert|plant|spine", "cacto|cacto|deserto|planta|espinho", "cactus", "nature"],
    ["🌲", "evergreen tree|tree|pine|forest|christmas", "pinheiro|árvore|pinheiro|floresta|natal", "evergreen_tree,tree,pine", "nature"],
    ["🌳", "deciduous tree|tree|forest|nature|leafy", "árvore|árvore|floresta|natureza|frondosa", "deciduous_tree,tree", "nature"],
    ["🌴", "palm tree|palm|beach|tropical|vacation", "palmeira|palmeira|praia|tropical|férias", "palm_tree,palm", "nature"],
    ["🍀", "four leaf clover|luck|clover|irish|st patrick", "trevo de quatro folhas|sorte|trevo|irlanda|são patrício", "four_leaf_clover,luck,clover", "nature"],
    ["🍁", "maple leaf|leaf|autumn|fall|canada", "folha de bordo|folha|outono|canadá|bordo", "maple_leaf,fallen_leaf", "nature"],
    ["🍂", "fallen leaf|leaf|autumn|fall|dry", "folha caída|folha|outono|seca|caída", "fallen_leaf,autumn", "nature"],
    ["🌍", "globe showing europe-africa|earth|world|globe|planet|europe|africa", "globo mostrando europa e áfrica|terra|mundo|planeta|globo|europa|áfrica", "earth_africa,globe,world", "nature"],
    ["🌎", "globe showing americas|earth|world|america|planet", "globo mostrando as américas|terra|mundo|américa|planeta", "earth_americas,globe", "nature"],
    ["🌏", "globe showing asia-australia|earth|world|asia|planet", "globo mostrando ásia e austrália|terra|mundo|ásia|planeta", "earth_asia,globe", "nature"],
    ["🌙", "crescent moon|moon|night|sleep|evening", "lua crescente|lua|noite|dormir|anoitecer", "crescent_moon,moon,night", "nature"],
    ["🌕", "full moon|moon|full|night|round", "lua cheia|lua|cheia|noite|redonda", "full_moon,moon", "nature"],
    ["☀️", "sun|sun|sunny|day|hot|sunshine", "sol|sol|dia|calor|ensolarado|brilho", "sun,sunny,sunshine", "nature"],
    ["⛅", "sun behind cloud|partly cloudy|sun|cloud|weather", "sol com nuvens|parcialmente nublado|sol|nuvem|tempo", "partly_sunny,partly_cloudy,sun_behind_cloud", "nature"],
    ["☁️", "cloud|cloud|cloudy|sky|weather", "nuvem|nuvem|nublado|céu|tempo", "cloud,cloudy", "nature"],
    ["🌧️", "cloud with rain|rain|rainy|storm|weather", "chuva|chuva|chovendo|tempestade|tempo", "rain_cloud,cloud_with_rain,rain", "nature"],
    ["⛈️", "cloud with lightning and rain|storm|thunder|lightning|rain", "tempestade|tempestade|trovão|raio|chuva", "thunderstorm,storm,cloud_with_lightning_and_rain", "nature"],
    ["🌩️", "cloud with lightning|lightning|storm|thunder|electric", "nuvem com raio|raio|tempestade|trovão|relâmpago", "cloud_with_lightning,lightning", "nature"],
    ["❄️", "snowflake|snow|cold|winter|ice", "floco de neve|neve|frio|inverno|gelo", "snowflake,snow,cold", "nature"],
    ["⛄", "snowman|snow|winter|christmas|cold", "boneco de neve|neve|inverno|natal|frio", "snowman,snowman_without_snow", "nature"],
    ["🔥", "fire|fire|hot|flame|lit|trending|burn", "fogo|fogo|chama|quente|pegando fogo|ardendo|popular", "fire,flame,hot", "nature"],
    ["🌈", "rainbow|rainbow|pride|colors|weather", "arco-íris|arco-íris|orgulho|cores|tempo", "rainbow,pride", "nature"],
    ["🌊", "water wave|wave|ocean|sea|water|surf", "onda|onda|mar|oceano|água|surfe", "ocean,wave,water_wave", "nature"],
    ["🌪️", "tornado|tornado|storm|wind|twister", "tornado|tornado|tempestade|vento|redemoinho", "tornado,cloud_with_tornado", "nature"],
    ["🌋", "volcano|volcano|eruption|lava|mountain", "vulcão|vulcão|erupção|lava|montanha", "volcano", "nature"],
    ["🌱", "seedling|plant|grow|new|sprout|nature", "muda de planta|planta|broto|crescer|novo|natureza", "seedling,sprout,plant", "nature"],
    ["🌿", "herb|plant|leaf|green|nature|tea", "erva|planta|folha|verde|natureza|chá", "herb,leaf,plant", "nature"],
    ["🍃", "leaf fluttering in wind|leaf|wind|nature|green", "folha ao vento|folha|vento|natureza|verde", "leaves,leaf_fluttering_in_wind", "nature"],
    ["🌾", "sheaf of rice|rice|wheat|grain|harvest", "espiga de arroz|arroz|trigo|grão|colheita", "ear_of_rice,sheaf_of_rice", "nature"],
    ["🌞", "sun with face|sun|happy|summer|bright", "sol com rosto|sol|feliz|verão|brilhante", "sun_with_face,sunny", "nature"],
    ["🌤️", "sun behind small cloud|sun|cloud|weather|mostly sunny", "sol com poucas nuvens|sol|nuvem|tempo|ensolarado", "sun_behind_small_cloud,mostly_sunny", "nature"],

    // Food & drink
    ["🍎", "red apple|apple|fruit|healthy|red", "maçã vermelha|maçã|fruta|saudável|vermelha", "apple,red_apple", "food"],
    ["🍏", "green apple|apple|fruit|sour|green", "maçã verde|maçã verde|fruta|azedo|verde", "green_apple,apple", "food"],
    ["🍌", "banana|banana|fruit|yellow|monkey", "banana|banana|fruta|amarela|macaco", "banana", "food"],
    ["🍇", "grapes|grapes|fruit|wine|purple", "uvas|uva|fruta|vinho|roxa", "grapes", "food"],
    ["🍓", "strawberry|strawberry|fruit|sweet|red|berry", "morango|morango|fruta|doce|vermelho", "strawberry", "food"],
    ["🍉", "watermelon|watermelon|fruit|summer|slice", "melancia|melancia|fruta|verão|fatia", "watermelon", "food"],
    ["🍊", "tangerine|orange|fruit|citrus|vitamin", "tangerina|tangerina|laranja|fruta|cítrica", "tangerine,orange", "food"],
    ["🍋", "lemon|lemon|citrus|sour|yellow", "limão|limão|cítrico|azedo|amarelo", "lemon,citrus", "food"],
    ["🍍", "pineapple|pineapple|fruit|tropical|tropical", "abacaxi|abacaxi|fruta|tropical|ananas", "pineapple", "food"],
    ["🥭", "mango|mango|fruit|tropical|sweet", "manga|manga|fruta|tropical|doce", "mango", "food"],
    ["🥝", "kiwi fruit|kiwi|fruit|green|sour", "kiwi|kiwi|fruta|verde|azedo", "kiwi_fruit,kiwi", "food"],
    ["🥑", "avocado|avocado|fruit|toast|healthy", "abacate|abacate|fruta|torrada|saudável", "avocado", "food"],
    ["🍅", "tomato|tomato|vegetable|red|salad", "tomate|tomate|legume|vermelho|salada", "tomato", "food"],
    ["🥕", "carrot|carrot|vegetable|orange|healthy", "cenoura|cenoura|legume|laranja|saudável", "carrot", "food"],
    ["🌽", "ear of corn|corn|maize|vegetable|popcorn", "espiga de milho|milho|milho verde|legume|pipoca", "corn,ear_of_corn", "food"],
    ["🥦", "broccoli|broccoli|vegetable|healthy|green", "brócolis|brócolis|legume|saudável|verde", "broccoli", "food"],
    ["🍄", "mushroom|mushroom|fungus|mario|toadstool", "cogumelo|cogumelo|fungo|mário|champignon", "mushroom", "food"],
    ["🍕", "pizza|pizza|food|slice|cheese|pepperoni", "pizza|pizza|comida|fatia|queijo|calabresa", "pizza,slice", "food"],
    ["🍔", "hamburger|hamburger|burger|fast food|cheeseburger", "hambúrguer|hambúrguer|lanche|fast food|x burguer", "hamburger,burger", "food"],
    ["🍟", "french fries|fries|chips|fast food|potato", "batata frita|batata frita|fritas|lanche|fast food", "fries,french_fries", "food"],
    ["🌭", "hot dog|hot dog|sausage|fast food|cachorro quente", "cachorro-quente|cachorro-quente|salsicha|lanche|hot dog", "hotdog,hot_dog", "food"],
    ["🌮", "taco|taco|mexican|food|tortilla", "taco|taco|mexicano|comida|tortilha", "taco", "food"],
    ["🌯", "burrito|burrito|mexican|wrap|food", "burrito|burrito|mexicano|comida|wrap", "burrito", "food"],
    ["🍣", "sushi|sushi|japanese|fish|rice", "sushi|sushi|japonês|peixe|arroz", "sushi", "food"],
    ["🍜", "steaming bowl|ramen|noodles|soup|hot", "tigela fumegante|lámen|macarrão|sopa|quente", "ramen,noodles,steaming_bowl", "food"],
    ["🍝", "spaghetti|spaghetti|pasta|noodles|italian", "espaguete|macarrão|massa|espaguete|italiano", "spaghetti,pasta", "food"],
    ["🍚", "cooked rice|rice|bowl|food|white rice", "arroz|arroz|tigela|comida|arroz branco", "rice,cooked_rice", "food"],
    ["🍞", "bread|bread|loaf|toast|bakery", "pão|pão|fatia|torrada|padaria", "bread,loaf", "food"],
    ["🥐", "croissant|croissant|bakery|french|bread", "croissant|croissant|padaria|francês|pão", "croissant", "food"],
    ["🥖", "baguette bread|baguette|bread|french|bakery", "baguete|baguete|pão|francês|padaria", "baguette_bread,baguette", "food"],
    ["🧀", "cheese wedge|cheese|dairy|yellow|food", "queijo|queijo|laticínio|amarelo|comida", "cheese,cheese_wedge", "food"],
    ["🥚", "egg|egg|breakfast|protein|food", "ovo|ovo|proteína|café da manhã|comida", "egg,egg2", "food"],
    ["🥓", "bacon|bacon|pork|breakfast|meat", "bacon|bacon|bacon|porco|café da manhã", "bacon", "food"],
    ["🥗", "green salad|salad|healthy|vegetables|lunch", "salada verde|salada|saudável|vegetais|almoço", "salad,green_salad", "food"],
    ["🍲", "pot of food|stew|soup|hot pot|food", "panela de comida|ensopado|sopa|cozido|comida", "stew,pot_of_food", "food"],
    ["🍰", "shortcake|cake|dessert|sweet|slice|birthday", "bolo|bolo|sobremesa|doce|fatia|aniversário", "cake,shortcake", "food"],
    ["🎂", "birthday cake|birthday|cake|party|celebration", "bolo de aniversário|aniversário|bolo|festa|comemoração", "birthday,birthday_cake,cake", "food"],
    ["🍫", "chocolate bar|chocolate|candy|sweet|snack", "chocolate|chocolate|doce|barra|lanche", "chocolate_bar,chocolate", "food"],
    ["🍿", "popcorn|popcorn|movie|cinema|snack", "pipoca|pipoca|cinema|filme|lanche", "popcorn", "food"],
    ["🍩", "doughnut|donut|doughnut|sweet|dessert", "rosquinha|rosquinha|donut|doce|sobremesa", "doughnut,donut", "food"],
    ["🍪", "cookie|cookie|biscuit|sweet|dessert", "biscoito|biscoito|bolacha|doce|sobremesa", "cookie,biscuit", "food"],
    ["🍦", "soft ice cream|ice cream|gelato|dessert|summer", "sorvete|sorvete|gelato|sobremesa|verão", "icecream,ice_cream,soft_ice_cream", "food"],
    ["☕", "hot beverage|coffee|tea|cafe|hot drink|cup", "café|café|xícara|quente|chá|cafezinho", "coffee,coffee_cup,hot_beverage,tea", "food"],
    ["🍵", "teacup without handle|tea|green tea|matcha|drink", "xícara de chá|chá|chá verde|matcha|bebida", "tea,teacup_without_handle", "food"],
    ["🧋", "bubble tea|boba|bubble tea|milk tea|drink", "chá de bolhas|bubble tea|chá com leite|bolhas|bebida", "bubble_tea,boba", "food"],
    ["🥤", "cup with straw|soda|drink|cold|straw|refresco", "copo com canudo|refrigerante|bebida|canudo|gelado", "soda,cup_with_straw", "food"],
    ["🍺", "beer mug|beer|drink|pub|cheers|bar", "caneca de cerveja|cerveja|bebida|bar|saúde|chope", "beer,beer_mug", "food"],
    ["🍻", "clinking beer mugs|cheers|beer|party|toast|brindar", "canecas de cerveja brindando|brinde|saúde|cerveja|festa|comemoração", "beers,cheers,clinking_beer_mugs", "food"],
    ["🥂", "clinking glasses|champagne|toast|celebration|cheers", "taças brindando|champanhe|brinde|comemoração|saúde", "champagne,clink_glasses,toast", "food"],
    ["🍷", "wine glass|wine|drink|red wine|alcohol", "taça de vinho|vinho|bebida|tinto|álcool", "wine_glass,wine", "food"],
    ["🍸", "cocktail glass|cocktail|drink|martini|bar", "taça de coquetel|coquetel|drink|martini|bar", "cocktail,cocktail_glass", "food"],
    ["🍹", "tropical drink|drink|cocktail|summer|vacation", "bebida tropical|drink|coquetel|verão|férias", "tropical_drink,cocktail", "food"],
    ["🧊", "ice|ice|cold|frozen|cube", "gelo|gelo|frio|congelado|cubo", "ice,ice_cube", "food"],
    ["🍯", "honey pot|honey|sweet|pot|bee", "pote de mel|mel|doce|pote|abelha", "honey_pot,honey", "food"],
    ["🌶️", "hot pepper|pepper|spicy|chili|hot", "pimenta|pimenta|picante|ardido|malagueta", "hot_pepper,chili_pepper,pepper", "food"],
    ["🧄", "garlic|garlic|vegetable|spice|flavor", "alho|alho|tempero|legume|sabor", "garlic", "food"],
    ["🧅", "onion|onion|vegetable|layers|cry", "cebola|cebola|legume|camadas|chorar", "onion", "food"],
    ["🥔", "potato|potato|vegetable|starch|fries", "batata|batata|legume|tubérculo|frita", "potato", "food"],

    // Activities & sports
    ["⚽", "soccer ball|soccer|football|ball|sport|futebol", "bola de futebol|futebol|bola|esporte|gol", "soccer,football,soccer_ball", "activity"],
    ["🏀", "basketball|basketball|ball|nba|sport", "basquete|basquete|bola|esporte|nba", "basketball", "activity"],
    ["🏈", "american football|football|ball|nfl|sport", "futebol americano|futebol americano|bola|nfl|esporte", "football,american_football,nfl", "activity"],
    ["⚾", "baseball|baseball|ball|mlb|sport", "beisebol|beisebol|bola|esporte|taco", "baseball", "activity"],
    ["🎾", "tennis|tennis|ball|racket|sport", "tênis|tênis|bola|raquete|esporte", "tennis,tennis_ball", "activity"],
    ["🏐", "volleyball|volleyball|ball|sport|beach", "vôlei|vôlei|bola|esporte|praia", "volleyball", "activity"],
    ["🏓", "ping pong|ping pong|table tennis|paddle|sport", "pingue-pongue|pingue-pongue|tênis de mesa|raquete|esporte", "ping_pong,table_tennis", "activity"],
    ["🏸", "badminton|badminton|shuttlecock|racket|sport", "badminton|badminton|peteca|raquete|esporte", "badminton", "activity"],
    ["🥊", "boxing glove|boxing|glove|fight|sport", "luva de boxe|boxe|luva|luta|esporte", "boxing_glove,boxing", "activity"],
    ["🏋️", "person lifting weights|gym|weightlifting|workout|fitness", "pessoa levantando peso|academia|musculação|treino|levantar peso", "weight_lifter,weightlifting,gym", "activity"],
    ["🚴", "person biking|cycling|bike|bicycle|sport", "pessoa andando de bicicleta|ciclismo|bicicleta|pedalar|esporte", "biking,cyclist,cycling", "activity"],
    ["🏃", "person running|run|running|jog|exercise", "pessoa correndo|correr|corrida|exercício|academia", "runner,running,run", "activity"],
    ["🧘", "person in lotus position|yoga|meditation|zen|relax", "pessoa na posição de lótus|ioga|meditação|zen|relaxar", "yoga,meditation,lotus_position", "activity"],
    ["🏊", "person swimming|swim|swimming|pool|sport", "pessoa nadando|nadar|natação|piscina|esporte", "swimmer,swimming", "activity"],
    ["⛷️", "skier|ski|snow|winter|sport", "esquiador|esqui|neve|inverno|esporte", "skier,ski", "activity"],
    ["🎮", "video game|game|gaming|controller|play|videogame", "videogame|jogo|games|controle|jogar|videogame", "video_game,gaming,controller", "activity"],
    ["🕹️", "joystick|arcade|game|retro|controller", "joystick|fliperama|jogo|retrô|controle", "joystick,arcade", "activity"],
    ["🎲", "game die|dice|game|random|luck|board game", "dado|dado|jogo|sorte|tabuleiro|aleatório", "dice,game_die", "activity"],
    ["🧩", "puzzle piece|puzzle|piece|jigsaw|game", "peça de quebra-cabeça|quebra-cabeça|peça|jogo|montar", "puzzle,jigsaw", "activity"],
    ["🎯", "bullseye|target|goal|focus|direct hit|dart", "alvo|alvo|meta|objetivo|foco|na mosca", "dart,target,bullseye,direct_hit", "activity"],
    ["🎉", "party popper|party|celebration|tada|congrats|confetti", "confete|festa|comemoração|parabéns|comemorar|confete", "tada,party,party_popper", "activity"],
    ["🎊", "confetti ball|confetti|celebrate|party|congrats", "bola de confete|confete|comemoração|festa|parabéns", "confetti_ball,confetti", "activity"],
    ["🎈", "balloon|balloon|party|birthday|celebration", "balão|balão|festa|aniversário|comemoração", "balloon,party", "activity"],
    ["🏆", "trophy|trophy|win|champion|award|prize", "troféu|troféu|vitória|campeão|prêmio|vencedor", "trophy,win", "activity"],
    ["🏅", "sports medal|medal|award|winner|prize", "medalha esportiva|medalha|prêmio|vencedor|conquista", "medal,sports_medal", "activity"],
    ["🥇", "1st place medal|first|gold|medal|winner", "medalha de primeiro lugar|primeiro lugar|ouro|medalha|vencedor", "1st_place_medal,gold_medal,first_place", "activity"],
    ["🥈", "2nd place medal|second|silver|medal", "medalha de segundo lugar|segundo lugar|prata|medalha", "2nd_place_medal,silver_medal", "activity"],
    ["🥉", "3rd place medal|third|bronze|medal", "medalha de terceiro lugar|terceiro lugar|bronze|medalha", "3rd_place_medal,bronze_medal", "activity"],
    ["🎸", "guitar|guitar|rock|music|instrument", "guitarra|guitarra|rock|música|instrumento", "guitar,rock", "activity"],
    ["🎹", "musical keyboard|piano|keyboard|music|instrument", "teclado musical|piano|teclado|música|instrumento", "musical_keyboard,piano", "activity"],
    ["🥁", "drum|drum|music|beat|instrument", "tambor|tambor|bateria|música|instrumento", "drum,bateria", "activity"],
    ["🎤", "microphone|microphone|mic|sing|karaoke|speak", "microfone|microfone|cantar|karaokê|falar", "microphone,mic,karaoke", "activity"],
    ["🎬", "clapper board|movie|film|cinema|action|director", "claquete|filme|cinema|ação|cena|diretor", "clapper,movie,film", "activity"],
    ["🎨", "artist palette|art|paint|palette|color|design", "paleta de tintas|arte|pintar|paleta|cor|design", "art,artist_palette,palette", "activity"],
    ["🎭", "performing arts|theater|drama|mask|acting", "artes cênicas|teatro|drama|máscara|atuação", "performing_arts,theater,theatre", "activity"],
    ["♟️", "chess pawn|chess|pawn|strategy|board game", "peão de xadrez|xadrez|peão|estratégia|tabuleiro", "chess_pawn,chess", "activity"],
    ["🎳", "bowling|bowling|pins|strike|game", "boliche|boliche|pinos|strike|jogo", "bowling", "activity"],
    ["🎣", "fishing pole|fishing|fish|hobby|rod", "vara de pesca|pesca|pescar|peixe|hobby", "fishing,fishing_pole_and_fish", "activity"],

    // Travel & places
    ["✈️", "airplane|plane|flight|travel|fly|trip", "avião|avião|voo|viajar|viagem|voe", "airplane,plane,flight", "travel"],
    ["🛫", "airplane departure|departure|takeoff|airport|travel", "avião decolando|decolagem|partida|aeroporto|viagem", "airplane_departure,departure", "travel"],
    ["🛬", "airplane arrival|arrival|landing|airport|travel", "avião pousando|chegada|pouso|aeroporto|viagem", "airplane_arrival,arrival", "travel"],
    ["🚗", "automobile|car|drive|vehicle|red car", "carro|carro|automóvel|dirigir|veículo", "car,red_car,automobile", "travel"],
    ["🚕", "taxi|taxi|cab|ride|car", "táxi|táxi|corrida|carro|transporte", "taxi,cab", "travel"],
    ["🚌", "bus|bus|transit|onibus|commute", "ônibus|ônibus|busão|transporte|coletivo", "bus,onibus", "travel"],
    ["🚲", "bicycle|bike|bicycle|cycle|ride", "bicicleta|bicicleta|bike|pedalar|magrela", "bike,bicycle", "travel"],
    ["🛴", "kick scooter|scooter|ride|electric|commute", "patinete|patinete|scooter|elétrico|transporte", "kick_scooter,scooter", "travel"],
    ["🚂", "locomotive|train|railway|steam|travel", "locomotiva|trem|locomotiva|ferrovia|viagem", "train,steam_locomotive,locomotive", "travel"],
    ["🚇", "metro|subway|metro|train|underground", "metrô|metrô|subway|trem|transporte", "metro,subway", "travel"],
    ["🚀", "rocket|rocket|launch|space|ship|fast", "foguete|foguete|lançamento|espaço|rápido|decolar", "rocket,launch,ship", "travel"],
    ["🛸", "flying saucer|ufo|alien|spaceship|flying saucer", "disco voador|disco voador|ufo|nave|alienígena", "flying_saucer,ufo", "travel"],
    ["🚁", "helicopter|helicopter|heli|chopper|fly", "helicóptero|helicóptero|helimóvel|voar|hélice", "helicopter,heli", "travel"],
    ["⛵", "sailboat|boat|sail|sea|yacht", "veleiro|veleiro|barco|vela|mar", "sailboat,boat", "travel"],
    ["🚢", "ship|ship|cruise|boat|vessel", "navio|navio|cruzeiro|barco|embarcação", "ship,cruise", "travel"],
    ["🏠", "house|home|house|building|family", "casa|casa|lar|moradia|residência", "house,home", "travel"],
    ["🏡", "house with garden|house|home|garden|yard", "casa com jardim|casa|lar|jardim|quintal", "house_with_garden,home", "travel"],
    ["🏢", "office building|office|work|company|building", "prédio de escritório|escritório|trabalho|empresa|prédio", "office,office_building", "travel"],
    ["🏥", "hospital|hospital|health|doctor|emergency", "hospital|hospital|saúde|médico|emergência", "hospital", "travel"],
    ["🏫", "school|school|study|education|college", "escola|escola|estudo|educação|colégio", "school", "travel"],
    ["🏦", "bank|bank|money|finance|building", "banco|banco|dinheiro|financeiro|prédio", "bank", "travel"],
    ["🏨", "hotel|hotel|stay|travel|lodging", "hotel|hotel|hospedagem|viagem|estadia", "hotel", "travel"],
    ["🏖️", "beach with umbrella|beach|vacation|sea|sun|umbrella", "praia|praia|férias|mar|sol|guarda-sol", "beach,beach_umbrella,beach_with_umbrella", "travel"],
    ["🗺️", "world map|map|travel|geography|world", "mapa-múndi|mapa|viagem|geografia|mundo", "map,world_map", "travel"],
    ["🧳", "luggage|suitcase|travel|trip|bag|baggage", "mala|mala|viagem|bagagem|maleta", "luggage,suitcase", "travel"],
    ["🛰️", "satellite|satellite|space|orbit|gps", "satélite|satélite|espaço|órbita|gps", "satellite,artificial_satellite", "travel"],
    ["🏔️", "snow-capped mountain|mountain|snow|peak|trekking", "montanha com neve|montanha|neve|pico|trilha", "mountain,snow_capped_mountain", "travel"],
    ["🏕️", "camping|camp|tent|outdoors|nature", "acampamento|acampamento|barraca|camping|natureza", "camping,camp", "travel"],
    ["🏰", "castle|castle|palace|fairy tale|fortress", "castelo|castelo|palácio|conto de fadas|fortaleza", "castle,european_castle", "travel"],
    ["🗽", "statue of liberty|new york|usa|statue|liberty", "estátua da liberdade|nova york|eua|estátua|liberdade", "statue_of_liberty,new_york", "travel"],
    ["🏟️", "stadium|stadium|arena|sports|event", "estádio|estádio|arena|esporte|evento", "stadium", "travel"],
    ["🌉", "bridge at night|bridge|night|city|golden gate", "ponte à noite|ponte|noite|cidade|ponte", "bridge_at_night,bridge", "travel"],
    ["🗿", "moai|statue|easter island|stone|head", "moai|estátua|ilha de páscoa|pedra|cabeça", "moai,statue", "travel"],

    // Objects & tools
    ["🎁", "wrapped gift|gift|present|birthday|box|surprise", "presente|presente|caixa de presente|aniversário|mimo|surpresa", "gift,present,wrapped_gift", "objects"],
    ["🎵", "musical note|music|note|song|melody|tune", "nota musical|música|nota|canção|melodia|som", "musical_note,music,note", "objects"],
    ["🎶", "musical notes|music|notes|song|melody|singing", "notas musicais|música|notas|canção|melodia|cantando", "notes,musical_notes,music", "objects"],
    ["🎧", "headphone|headphones|music|audio|listen|headset", "fone de ouvido|fone|headphone|música|áudio|headset", "headphones,headphone,headset", "objects"],
    ["🎙️", "studio microphone|microphone|studio|podcast|record", "microfone de estúdio|microfone|estúdio|podcast|gravar", "studio_microphone,podcast", "objects"],
    ["📻", "radio|radio|fm|broadcast|music", "rádio|rádio|fm|transmissão|música", "radio,fm", "objects"],
    ["📺", "television|tv|television|watch|screen", "televisão|tv|televisão|assistir|tela", "tv,television", "objects"],
    ["📷", "camera|camera|photo|picture|photograph", "câmera|câmera|foto|fotografia|fotografar", "camera,photo", "objects"],
    ["📸", "camera with flash|camera|flash|photo|selfie|picture", "câmera com flash|câmera|flash|foto|selfie|fotografia", "camera_flash,camera_with_flash,selfie", "objects"],
    ["📹", "video camera|video|camera|record|film", "câmera de vídeo|vídeo|câmera|gravar|filmar", "video_camera,video", "objects"],
    ["📁", "file folder|folder|files|directory|organize", "pasta|pasta|arquivos|diretório|organizar", "folder,file_folder", "objects"],
    ["📂", "open file folder|folder|open|files|directory", "pasta aberta|pasta|aberta|arquivos|diretório", "open_file_folder,folder_open", "objects"],
    ["📄", "page facing up|document|file|page|paper|text", "página virada para cima|documento|arquivo|página|papel|texto", "page_facing_up,document,page", "objects"],
    ["📃", "page with curl|document|page|curl|text", "página com dobra|documento|página|dobra|texto", "page_with_curl,document", "objects"],
    ["📝", "memo|note|write|memo|edit|pencil", "memorando|nota|anotação|escrever|editar|memorando", "memo,note", "objects"],
    ["📌", "pushpin|pin|pinned|favorite|marker|fix", "tachinha|tachinha|fixar|alfinete|favorito|marcador", "pushpin,pin,round_pushpin", "objects"],
    ["📎", "paperclip|clip|attach|attachment|paper", "clipe de papel|clipe|anexar|anexo|papel", "paperclip,clip,paperclips", "objects"],
    ["✂️", "scissors|scissors|cut|snip|trim", "tesoura|tesoura|cortar|recortar|podar", "scissors,cut", "objects"],
    ["🔍", "magnifying glass tilted left|search|find|zoom|magnifier|look", "lupa|buscar|pesquisa|lupa|procurar|procurar", "search,magnifying_glass,mag", "objects"],
    ["🔎", "magnifying glass tilted right|search|find|zoom|right|look", "lupa para a direita|buscar|pesquisa|lupa|procurar|direita", "mag_right,magnifying_glass", "objects"],
    ["🗑️", "wastebasket|trash|delete|bin|garbage|recycle", "lixeira|lixeira|excluir|lixo|apagar|deletar", "trash,wastebasket,bin", "objects"],
    ["🗓️", "spiral calendar|calendar|date|schedule|planner", "calendário|calendário|data|agenda|planejamento", "calendar,spiral_calendar,date", "objects"],
    ["📅", "calendar|calendar|date|schedule|day", "calendário|calendário|data|agenda|dia", "date,calendar", "objects"],
    ["⏰", "alarm clock|alarm|clock|wake up|time|morning", "despertador|despertador|relógio|acordar|hora|alarme", "alarm_clock,alarm,clock", "objects"],
    ["⏳", "hourglass not done|time|waiting|hourglass|sand|timer", "ampulheta|ampulheta|tempo|espera|areia|temporizador", "hourglass,sand,time", "objects"],
    ["⌛", "hourglass done|time|hourglass|done|timer", "ampulheta cheia|ampulheta|tempo|fim|temporizador", "hourglass_done,hourglass_flowing_sand", "objects"],
    ["🔋", "battery|battery|power|charge|energy", "bateria|bateria|energia|carga|pilha", "battery,full_battery", "objects"],
    ["🔌", "electric plug|plug|power|energy|outlet|socket", "plugue|tomada|plugue|energia|conector|tomada", "electric_plug,plug", "objects"],
    ["💰", "money bag|money|bag|rich|cash|dollar", "saco de dinheiro|dinheiro|grana|saco|rico|dólar", "moneybag,money,bag", "objects"],
    ["💵", "dollar banknote|money|dollar|cash|bill|note", "nota de dólar|dinheiro|dólar|nota|cédula|grana", "dollar,banknote,money", "objects"],
    ["💳", "credit card|card|payment|credit|buy|bank", "cartão de crédito|cartão|pagamento|crédito|compra|banco", "credit_card,card", "objects"],
    ["🪙", "coin|coin|money|gold|silver", "moeda|moeda|dinheiro|ouro|prata", "coin,money", "objects"],
    ["🧹", "broom|broom|clean|sweep|tidy", "vassoura|vassoura|limpar|varrer|faxina", "broom,clean", "objects"],
    ["🧼", "soap|soap|clean|wash|hygiene", "sabonete|sabonete|limpar|lavar|higiene", "soap,wash", "objects"],
    ["🛒", "shopping cart|cart|shopping|buy|market|groceries", "carrinho de compras|carrinho|compras|mercado|supermercado", "cart,shopping_cart", "objects"],
    ["🛍️", "shopping bags|shopping|bags|buy|store", "sacolas de compras|compras|sacolas|loja|comprar", "shopping,shopping_bags", "objects"],
    ["🚪", "door|door|exit|enter|entrance", "porta|porta|sair|entrar|entrada", "door,exit", "objects"],
    ["🪑", "chair|chair|seat|furniture|sit", "cadeira|cadeira|assento|móvel|sentar", "chair,seat", "objects"],
    ["🛏️", "bed|bed|sleep|hotel|furniture", "cama|cama|dormir|hotel|móvel", "bed,sleep", "objects"],
    ["🚽", "toilet|toilet|bathroom|wc|restroom", "vaso sanitário|vaso sanitário|banheiro|privada|sanitário", "toilet,wc", "objects"],
    ["🧻", "roll of paper|toilet paper|paper roll|kitchen roll", "rolo de papel|papel higiênico|rolo de papel|papel toalha", "roll_of_paper,toilet_paper", "objects"],
    ["🧭", "compass|compass|navigation|direction|explore", "bússola|bússola|navegação|direção|explorar", "compass,navigation", "objects"],
    ["🔭", "telescope|telescope|astronomy|space|stars", "telescópio|telescópio|astronomia|espaço|estrelas", "telescope,astronomy", "objects"],
    ["🔬", "microscope|microscope|science|lab|research", "microscópio|microscópio|ciência|laboratório|pesquisa", "microscope,science", "objects"],
    ["🧪", "test tube|science|experiment|lab|chemistry", "tubo de ensaio|ciência|experimento|laboratório|química", "test_tube,science", "objects"],
    ["💊", "pill|medicine|pill|drug|health|medication", "comprimido|remédio|comprimido|medicamento|saúde|pílula", "pill,medicine", "objects"],
    ["🩹", "adhesive bandage|bandage|hurt|patch|first aid", "curativo|curativo|machucado|band-aid|primeiros socorros", "adhesive_bandage,bandage", "objects"],
    ["💡", "light bulb|idea|light|bulb|tip|creative", "lâmpada|ideia|luz|lâmpada|dica|criativo", "bulb,idea,light_bulb", "objects"],
    ["🔦", "flashlight|flashlight|torch|light|dark", "lanterna|lanterna|tocha|luz|escuro", "flashlight,torch", "objects"],
    ["🔒", "locked|lock|secure|private|password|security", "cadeado fechado|cadeado|trancado|seguro|privado|senha", "lock,locked,secure", "objects"],
    ["🔓", "unlocked|unlock|open|access|security", "cadeado aberto|destrancado|aberto|acesso|segurança", "unlock,unlocked,open_lock", "objects"],
    ["🔑", "key|key|unlock|password|access|login", "chave|chave|senha|acesso|abrir|login", "key,old_key", "objects"],
    ["🔨", "hammer|hammer|tool|build|repair", "martelo|martelo|ferramenta|construir|consertar", "hammer,tool", "objects"],
    ["🛠️", "hammer and wrench|tools|repair|settings|build|fix", "martelo e chave inglesa|ferramentas|conserto|configurações|construir|reparar", "tools,hammer_and_wrench,hammer_and_wrench", "objects"],
    ["⚙️", "gear|settings|gear|config|setup|preferences|cog", "engrenagem|configurações|ajustes|engrenagem|preferências|engrenagem", "gear,settings,cog", "objects"],
    ["🖥️", "desktop computer|computer|desktop|monitor|pc|screen", "computador de mesa|computador|desktop|monitor|pc|tela", "desktop_computer,computer,desktop", "objects"],
    ["💻", "laptop|laptop|computer|notebook|pc", "notebook|notebook|laptop|computador|portátil", "laptop,computer", "objects"],
    ["⌨️", "keyboard|keyboard|typing|type|computer", "teclado|teclado|digitar|digitação|computador", "keyboard,typing", "objects"],
    ["🖱️", "computer mouse|mouse|click|cursor|computer", "mouse de computador|mouse|clique|cursor|computador", "computer_mouse,mouse", "objects"],
    ["🖨️", "printer|printer|print|paper|office", "impressora|impressora|imprimir|papel|escritório", "printer,print", "objects"],
    ["📱", "mobile phone|phone|smartphone|mobile|cell|iphone", "celular|celular|telefone|smartphone|iphone|mobile", "phone,mobile_phone,iphone,smartphone", "objects"],
    ["☎️", "telephone|telephone|call|phone|landline", "telefone|telefone|ligar|telefone fixo|chamada", "telephone,phone,telephone_receiver", "objects"],
    ["📞", "telephone receiver|phone|call|receiver|ring", "gancho de telefone|telefone|ligar|chamada|atender", "telephone_receiver,phone", "objects"],
    ["📟", "pager|pager|beeper|device", "pager|pager|bipe|aparelho", "pager", "objects"],
    ["📡", "satellite antenna|antenna|satellite|signal|dish", "antena parabólica|antena|satélite|sinal|parabólica", "satellite_antenna,antenna,signal", "objects"],
    ["🔔", "bell|bell|notification|ring|alert|alarm", "sino|sino|notificação|alarme|toque|alerta", "bell,notification,ring", "objects"],
    ["🔕", "bell with slash|mute|silent|no notifications|quiet", "sino cortado|silenciar|mudo|sem notificações|quieto", "no_bell,bell_with_slash,mute", "objects"],
    ["🔇", "muted speaker|mute|silent|no sound|quiet", "alto-falante sem som|mudo|silenciar|sem som|quieto", "mute,muted_speaker,silent", "objects"],
    ["🔈", "speaker low volume|volume|sound|speaker|low", "alto-falante com volume baixo|volume|som|alto-falante|baixo", "speaker,low_volume", "objects"],
    ["🔉", "speaker medium volume|volume|sound|speaker|medium", "alto-falante com volume médio|volume|som|alto-falante|médio", "sound,medium_volume", "objects"],
    ["🔊", "speaker high volume|volume|sound|loud|audio|speaker", "alto-falante com volume alto|volume|som|áudio|alto|alto-falante", "loud_sound,high_volume,speaker", "objects"],
    ["📢", "loudspeaker|loudspeaker|announcement|megaphone|broadcast", "megafone|megafone|anúncio|chamar|transmissão", "loudspeaker,megaphone", "objects"],
    ["📣", "megaphone|megaphone|cheer|announcement|shout", "megafone|megafone|torcida|anúncio|gritar", "megaphone,cheering_megaphone", "objects"],
    ["📦", "package|package|box|shipping|delivery|parcel", "pacote|pacote|caixa|entrega|encomenda|frete", "package,box,parcel", "objects"],
    ["📚", "books|books|library|study|read|book", "livros|livros|biblioteca|estudo|ler|leitura", "books,book,library", "objects"],
    ["📖", "open book|book|read|open|study|learning", "livro aberto|livro|ler|aberto|estudo|leitura", "book,open_book,read", "objects"],
    ["📕", "closed book|book|closed|read|textbook", "livro fechado|livro|fechado|leitura|didático", "closed_book,book", "objects"],
    ["📓", "notebook|notebook|journal|notes|diary", "caderno|caderno|diário|notas|agenda", "notebook,journal", "objects"],
    ["📰", "newspaper|newspaper|news|press|article", "jornal|jornal|notícias|imprensa|notícia", "newspaper,news", "objects"],
    ["🏷️", "label|label|tag|price|sale", "etiqueta|etiqueta|tag|preço|promoção", "label,tag", "objects"],
    ["✏️", "pencil|pencil|write|edit|draw|school", "lápis|lápis|escrever|editar|desenhar|escola", "pencil,edit,write", "objects"],
    ["🖊️", "pen|pen|write|sign|office", "caneta|caneta|escrever|assinar|escritório", "pen,lower_left_pen", "objects"],
    ["🖌️", "paintbrush|paintbrush|paint|brush|art", "pincel|pincel|pintar|arte|broxa", "paintbrush,brush", "objects"],
    ["📏", "straight ruler|ruler|measure|straight|length", "régua|régua|medir|reta|comprimento", "straight_ruler,ruler", "objects"],
    ["🛡️", "shield|shield|security|protect|defense|safe", "escudo|escudo|segurança|proteger|defesa|proteção", "shield,security,safe", "objects"],
    ["🧲", "magnet|magnet|attract|magnetic|horseshoe", "ímã|ímã|atrair|magnético|ferradura", "magnet,magnet_icon", "objects"],
    ["🧯", "fire extinguisher|extinguisher|fire|safety|emergency", "extintor de incêndio|extintor|fogo|segurança|emergência", "fire_extinguisher,extinguisher", "objects"],
    ["🪞", "mirror|mirror|reflection|vanity|glass", "espelho|espelho|reflexo|penteadeira|vidro", "mirror,reflection", "objects"],
    ["🧸", "teddy bear|teddy bear|toy|plush|bear|stuffed", "urso de pelúcia|ursinho|pelúcia|brinquedo|urso", "teddy_bear,teddy,toy", "objects"],
    ["🪅", "piñata|pinata|party|mexican|candy", "piñata|piñata|festa|mexicano|doces", "pinata,piñata", "objects"],
    ["🎏", "carp streamer|carp|streamer|japanese|children's day", "bandeira de carpas|carpa|bandeira|japonês|dia das crianças", "carp_streamer,flags", "objects"],

    // Symbols
    ["✅", "check mark button|check|done|ok|confirmed|success|approved", "botão de confirmação|certo|feito|ok|confirmado|sucesso|aprovado", "white_check_mark,check,done,approved", "symbols"],
    ["✔️", "check mark|check|done|tick|confirmed|yes", "marca de verificação|certo|feito|confirmado|sim|tique", "heavy_check_mark,check_mark,tick", "symbols"],
    ["☑️", "check box with check|checkbox|checked|done|tick", "caixa marcada|caixa de seleção|marcado|feito|confirmado", "ballot_box_with_check,checkbox", "symbols"],
    ["❌", "cross mark|no|wrong|error|cancel|delete|incorrect", "marca de x|errado|não|cancelar|erro|incorreto|xis", "x,cross_mark,no,incorrect", "symbols"],
    ["❎", "cross mark button|no|cancel|wrong|stop", "botão de x|não|cancelar|errado|parar", "negative_squared_cross_mark,cancel", "symbols"],
    ["⭕", "hollow red circle|circle|ok|ring|correct", "círculo vermelho vazio|círculo|ok|anel|certo", "circle,o,red_circle", "symbols"],
    ["❗", "exclamation mark|important|warning|alert|attention|exclamation", "ponto de exclamação|importante|atenção|alerta|exclamação", "exclamation,heavy_exclamation_mark,important", "symbols"],
    ["❓", "question mark|question|help|doubt|ask", "ponto de interrogação|pergunta|dúvida|ajuda|interrogação", "question,question_mark,help", "symbols"],
    ["‼️", "double exclamation mark|exclamation|bangbang|important|alert", "ponto de exclamação duplo|exclamação|importante|alerta|dupla", "bangbang,double_exclamation_mark", "symbols"],
    ["⁉️", "exclamation question mark|question|exclamation|surprise|interrobang", "ponto de interrogação e exclamação|pergunta|exclamação|surpresa|interrogação", "interrobang,question_exclamation", "symbols"],
    ["⚠️", "warning|warning|caution|alert|attention|danger", "aviso|aviso|alerta|cuidado|atenção|perigo", "warning,caution,alert", "symbols"],
    ["🚫", "prohibited|prohibited|no|forbidden|banned|blocked", "proibido|proibido|não|bloqueado|banido|proibido", "no_entry_sign,prohibited,forbidden", "symbols"],
    ["⛔", "no entry|no entry|stop|forbidden|do not enter", "entrada proibida|entrada proibida|pare|proibido|não entre", "no_entry,do_not_enter", "symbols"],
    ["♻️", "recycling symbol|recycle|ecology|reuse|green|environment", "símbolo de reciclagem|reciclagem|ecologia|reutilizar|verde|meio ambiente", "recycle,recycling_symbol", "symbols"],
    ["➕", "plus|plus|add|sum|math|more", "sinal de mais|mais|adicionar|soma|matemática", "heavy_plus_sign,plus,add", "symbols"],
    ["➖", "minus|minus|subtract|math|less", "sinal de menos|menos|subtrair|matemática|retirar", "heavy_minus_sign,minus,subtract", "symbols"],
    ["✖️", "multiply|multiply|times|math|cross", "sinal de multiplicação|multiplicar|vezes|matemática|xis", "heavy_multiplication_x,multiply,times", "symbols"],
    ["➗", "divide|divide|division|math|obelus", "sinal de divisão|dividir|divisão|matemática|dividido", "heavy_division_sign,divide,division", "symbols"],
    ["🟰", "heavy equals sign|equals|equal|math|same", "sinal de igual|igual|iguais|matemática|equivalente", "heavy_equals_sign,equals", "symbols"],
    ["➡️", "right arrow|right|arrow|next|east", "seta para a direita|direita|seta|próximo|leste", "arrow_right,right_arrow,arrow_forward", "symbols"],
    ["⬅️", "left arrow|left|arrow|back|west", "seta para a esquerda|esquerda|seta|voltar|oeste", "arrow_left,left_arrow,arrow_backward", "symbols"],
    ["⬆️", "up arrow|up|arrow|north|increase", "seta para cima|cima|seta|norte|subir", "arrow_up,up_arrow", "symbols"],
    ["⬇️", "down arrow|down|arrow|south|decrease", "seta para baixo|baixo|seta|sul|descer", "arrow_down,down_arrow", "symbols"],
    ["🔄", "counterclockwise arrows button|refresh|reload|sync|loop|update", "setas em sentido anti-horário|atualizar|recarregar|sincronizar|repetir|girar", "arrows_counterclockwise,refresh,sync,reload", "symbols"],
    ["🔁", "repeat button|repeat|loop|again|cycle", "botão de repetir|repetir|loop|de novo|ciclo", "repeat,loop", "symbols"],
    ["🔂", "repeat single button|repeat once|single|loop|one", "botão de repetir uma vez|repetir uma vez|uma vez|loop|música", "repeat_one,repeat_one_track", "symbols"],
    ["▶️", "play button|play|start|go|resume", "botão de reproduzir|reproduzir|tocar|iniciar|play", "play_button,play,arrow_forward_play", "symbols"],
    ["⏸️", "pause button|pause|hold|wait|stop", "botão de pausa|pausar|pausa|esperar|parar", "pause_button,pause", "symbols"],
    ["⏹️", "stop button|stop|end|halt", "botão de parar|parar|fim|interromper", "stop_button,stop", "symbols"],
    ["⏭️", "next track button|next|skip|forward|song", "botão de próxima faixa|próxima|avançar|pular|música", "next_track_button,next_track,next", "symbols"],
    ["⏮️", "last track button|previous|back|rewind|song", "botão de faixa anterior|anterior|voltar|retroceder|música", "previous_track_button,previous_track,previous", "symbols"],
    ["🔀", "shuffle tracks button|shuffle|random|mix|crossed", "botão de músicas aleatórias|aleatório|embaralhar|shuffle|mixar", "shuffle,twisted_rightwards_arrows,random", "symbols"],
    ["⭐", "star|star|favorite|bookmark|rating|save", "estrela|estrela|favorito|avaliação|salvar|marcador", "star,favorite", "symbols"],
    ["🌟", "glowing star|star|sparkle|shining|glowing|favorite", "estrela brilhante|estrela|brilho|cintilante|favorito|radiante", "star2,glowing_star,sparkle", "symbols"],
    ["✨", "sparkles|sparkles|shiny|new|magic|clean|glitter", "brilhos|brilhos|magia|novo|limpeza|cintilante", "sparkles,magic,shiny", "symbols"],
    ["💫", "dizzy|dizzy|star|sparkle|shooting star", "tonto|tonto|estrela|brilho|estrela cadente", "dizzy,star_struck", "symbols"],
    ["💥", "collision|boom|explosion|bang|impact|crash", "colisão|explosão|boom|impacto|batida|pow", "boom,collision,explosion", "symbols"],
    ["💯", "hundred points|100|perfect|score|agree|hundred", "cem pontos|cem|perfeito|nota máxima|concordo|100", "100,hundred,hundred_points", "symbols"],
    ["🆗", "ok button|ok|okay|button|good", "botão ok|ok|certo|beleza|botão", "ok,ok_button,okay", "symbols"],
    ["🆕", "new button|new|fresh|button|update", "botão new|novo|novidade|botão|lançamento", "new,new_button", "symbols"],
    ["🆓", "free button|free|gratis|button|complimentary", "botão free|grátis|livre|gratuito|botão", "free,free_button", "symbols"],
    ["🆘", "sos button|sos|help|emergency|button", "botão sos|sos|socorro|ajuda|emergência", "sos,sos_button,help", "symbols"],
    ["🔝", "top arrow|top|up|best|button", "seta top|topo|topo da lista|melhor|para cima", "top,top_arrow", "symbols"],
    ["🆙", "up button|up|upgrade|button|new", "botão up|para cima|atualizar|melhorar|subir", "up,up_button,upgrade", "symbols"],
    ["💬", "speech balloon|message|chat|comment|talk|balloon", "balão de fala|mensagem|conversa|chat|comentário|falar", "speech_balloon,chat,comment,message", "symbols"],
    ["💭", "thought balloon|thought|think|idea|balloon", "balão de pensamento|pensamento|ideia|imaginar|sonhar", "thought_balloon,thinking", "symbols"],
    ["🗯️", "right anger bubble|angry|shout|argument|bubble", "balão de fala irritado|raiva|grito|discussão|briga", "right_anger_bubble,anger", "symbols"],
    ["💤", "zzz|sleep|zzz|tired|snore|night", "zzz|sono|dormir|cansado|roncar|dormindo", "zzz,sleeping", "symbols"],
    ["💢", "anger symbol|anger|angry|mad|comic", "símbolo de raiva|raiva|irritado|bravo|quadrinhos", "anger,anger_symbol", "symbols"],
    ["💨", "dashing away|dash|wind|fast|run|fart", "sopro|corrida|vento|rápido|fuga|peido", "dash,dashing_away,wind", "symbols"],
    ["💦", "sweat droplets|sweat|water|drops|wet", "gotas de suor|suor|gotas|água|molhado", "sweat_drops,droplets", "symbols"],
    ["💧", "droplet|drop|water|droplet|tear", "gota|gota|água|pingo|lágrima", "droplet,drop,water_drop", "symbols"],
    ["❤️‍🔥", "heart on fire|love|passion|burning|desire", "coração em chamas|amor|paixão|ardente|desejo", "heart_on_fire,passion", "hearts"],
    ["♾️", "infinity|infinity|forever|infinite|eternity", "infinito|infinito|para sempre|eternidade|sem fim", "infinity,infinite", "symbols"],
    ["🆚", "vs button|vs|versus|button|against", "botão vs|vs|versus|contra|botão", "vs,versus", "symbols"],
    ["🅰️", "a button|a|blood type|button|letter", "botão a|a|tipo sanguíneo|botão|letra", "a,a_button", "symbols"],
    ["🅱️", "b button|b|blood type|button|letter", "botão b|b|tipo sanguíneo|botão|letra", "b,b_button", "symbols"],
    ["🈁", "japanese here button|here|japanese|button|katakana", "botão aqui em japonês|aqui|japonês|botão|katakana", "koko,japanese_here", "symbols"],
    ["™️", "trade mark|trademark|tm|brand|legal", "marca registrada|marca registrada|tm|marca|legal", "tm,trade_mark,trademark", "symbols"],
    ["©️", "copyright|copyright|copy|legal|license", "direitos autorais|direitos autorais|copyright|cópia|licença", "copyright,copy", "symbols"],
    ["®️", "registered|registered|trademark|brand|legal", "registrado|registrado|marca registrada|marca|legal", "registered,reg", "symbols"],

    // Flags
    ["🏳️", "white flag|flag|surrender|peace|truce", "bandeira branca|bandeira|rendição|paz|trégua", "white_flag,flag", "flags"],
    ["🏁", "chequered flag|finish|race|flag|checkered|start", "bandeira quadriculada|chegada|corrida|bandeira|largada|quadriculada", "checkered_flag,finish,chequered_flag", "flags"],
    ["🚩", "triangular flag|flag|warning|red flag|alert", "bandeira triangular|bandeira|alerta|bandeira vermelha|aviso", "triangular_flag_on_post,flag,red_flag", "flags"],
    ["🏴", "black flag|flag|pirate|black|anarchy", "bandeira preta|bandeira|pirata|preta|anarquia", "black_flag,flag", "flags"],
    ["🏳️‍🌈", "rainbow flag|pride|lgbt|rainbow|flag|lgbtq", "bandeira arco-íris|orgulho|lgbt|arco-íris|bandeira|lgbtq", "rainbow_flag,pride,lgbt", "flags"],
    ["🏴‍☠️", "pirate flag|pirate|skull|jolly roger|flag", "bandeira pirata|pirata|caveira|bandeira|jolly roger", "pirate_flag,flag", "flags"],
    ["🇧🇷", "flag brazil|brazil|brasil|country|flag|br", "bandeira do brasil|brasil|país|bandeira|br", "brazil,flag_br,br", "flags"],
    ["🇵🇹", "flag portugal|portugal|country|flag|pt", "bandeira de portugal|portugal|país|bandeira|pt", "portugal,flag_pt,pt", "flags"],
    ["🇺🇸", "flag united states|usa|united states|america|country|flag", "bandeira dos estados unidos|eua|estados unidos|américa|país|bandeira", "us,usa,flag_us,united_states", "flags"],
    ["🇬🇧", "flag united kingdom|uk|britain|england|country|flag", "bandeira do reino unido|reino unido|inglaterra|grã-bretanha|país|bandeira", "gb,uk,flag_gb,united_kingdom", "flags"],
    ["🇪🇸", "flag spain|spain|espana|country|flag", "bandeira da espanha|espanha|país|bandeira", "es,spain,flag_es", "flags"],
    ["🇫🇷", "flag france|france|country|flag", "bandeira da frança|frança|país|bandeira", "fr,france,flag_fr", "flags"],
    ["🇩🇪", "flag germany|germany|deutschland|country|flag", "bandeira da alemanha|alemanha|país|bandeira", "de,germany,flag_de", "flags"],
    ["🇮🇹", "flag italy|italy|italia|country|flag", "bandeira da itália|itália|país|bandeira", "it,italy,flag_it", "flags"],
    ["🇯🇵", "flag japan|japan|country|flag", "bandeira do japão|japão|país|bandeira", "jp,japan,flag_jp", "flags"],
    ["🇦🇷", "flag argentina|argentina|country|flag", "bandeira da argentina|argentina|país|bandeira", "ar,argentina,flag_ar", "flags"],
    ["🇨🇳", "flag china|china|country|flag", "bandeira da china|china|país|bandeira", "cn,china,flag_cn", "flags"],
    ["🇲🇽", "flag mexico|mexico|country|flag", "bandeira do méxico|méxico|país|bandeira", "mx,mexico,flag_mx", "flags"],
    ["🇨🇦", "flag canada|canada|country|flag", "bandeira do canadá|canadá|país|bandeira", "ca,canada,flag_ca", "flags"],
    ["🇺🇾", "flag uruguay|uruguay|country|flag", "bandeira do uruguai|uruguai|país|bandeira", "uy,uruguay,flag_uy", "flags"],
    ["🇨🇱", "flag chile|chile|country|flag", "bandeira do chile|chile|país|bandeira", "cl,chile,flag_cl", "flags"],
    ["🇦🇴", "flag angola|angola|country|flag", "bandeira de angola|angola|país|bandeira", "ao,angola,flag_ao", "flags"],
    ["🇲🇿", "flag mozambique|mozambique|country|flag", "bandeira de moçambique|moçambique|país|bandeira", "mz,mozambique,flag_mz", "flags"],
    ["🇨🇻", "flag cape verde|cape verde|cabo verde|country|flag", "bandeira de cabo verde|cabo verde|país|bandeira", "cv,cape_verde,flag_cv", "flags"]
];

var EMOJI_BASE = buildEmojiBase();

// English output symbols for units whose Portuguese symbols differ.
var ENGLISH_UNIT_SYMBOLS = { wk: "wk", mo: "mo", yr: "yr" };

// Unit rows: [id, symbol, dimension, factor, aliases]. Temperature uses affine
// formulas in convertValue, so its factor is unused.
var UNIT_ROWS = [
    // Length (base metre)
    ["mm", "mm", "length", 0.001, ["mm", "milimetro", "millimeter", "millimetre"]],
    ["cm", "cm", "length", 0.01, ["cm", "centimetro", "centimeter", "centimetre"]],
    ["dm", "dm", "length", 0.1, ["dm", "decimetro", "decimeter"]],
    ["m", "m", "length", 1, ["m", "metro", "meter", "metre"]],
    ["km", "km", "length", 1000, ["km", "quilometro", "kilometro", "kilometer", "kilometre"]],
    ["in", "in", "length", 0.0254, ["in", "inch", "inches", "polegada"]],
    ["ft", "ft", "length", 0.3048, ["ft", "foot", "feet", "pe"]],
    ["yd", "yd", "length", 0.9144, ["yd", "yard", "jarda"]],
    ["mi", "mi", "length", 1609.344, ["mi", "mile", "miles", "milha"]],
    ["nmi", "nmi", "length", 1852, ["nmi", "nauticalmile", "milhanautica", "milhasnauticas"]],
    // Mass (base kilogram)
    ["mg", "mg", "mass", 0.000001, ["mg", "miligrama", "milligram"]],
    ["g", "g", "mass", 0.001, ["g", "grama", "gram"]],
    ["kg", "kg", "mass", 1, ["kg", "quilograma", "kilogram", "quilo", "kilo"]],
    ["t", "t", "mass", 1000, ["t", "tonelada", "tonne", "metricton", "ton"]],
    ["oz", "oz", "mass", 0.028349523125, ["oz", "onca", "ounce"]],
    ["lb", "lb", "mass", 0.45359237, ["lb", "lbs", "libra", "pound"]],
    ["st", "st", "mass", 6.35029318, ["st", "stone"]],
    // Volume (base litre; US customary for tsp/tbsp/cup/pt/qt/gal)
    ["ml", "mL", "volume", 0.001, ["ml", "mililitro", "milliliter", "millilitre", "cc"]],
    ["cl", "cL", "volume", 0.01, ["cl", "centilitro", "centiliter"]],
    ["dl", "dL", "volume", 0.1, ["dl", "decilitro", "deciliter"]],
    ["l", "L", "volume", 1, ["l", "litro", "liter", "litre"]],
    ["m3", "m³", "volume", 1000, ["m3", "metrocubico", "cubicmeter", "cubicmetre"]],
    ["tsp", "tsp", "volume", 0.00492892159375, ["tsp", "teaspoon", "colherdecha", "colherxinica"]],
    ["tbsp", "tbsp", "volume", 0.01478676478125, ["tbsp", "tablespoon", "colher", "colheres", "colherdesopa"]],
    ["floz", "fl oz", "volume", 0.0295735295625, ["floz", "fluidounce", "oncafluida"]],
    ["cup", "cup", "volume", 0.2365882365, ["cup", "xicara", "xicaras"]],
    ["pt", "pt", "volume", 0.473176473, ["pt", "pint", "pinta"]],
    ["qt", "qt", "volume", 0.946352946, ["qt", "quart"]],
    ["gal", "gal", "volume", 3.785411784, ["gal", "gallon", "galao", "galoes"]],
    // Time (base second; month = 30 days and year = 365 days for estimates)
    ["ms", "ms", "time", 0.001, ["ms", "milissegundo", "millisecond"]],
    ["s", "s", "time", 1, ["s", "seg", "segundo", "second", "sec"]],
    ["min", "min", "time", 60, ["min", "minuto", "minute"]],
    ["h", "h", "time", 3600, ["h", "hr", "hora", "hour"]],
    ["d", "d", "time", 86400, ["d", "dia", "day"]],
    ["wk", "sem", "time", 604800, ["wk", "sem", "semana", "semanas", "week", "weeks"]],
    ["mo", "mês", "time", 2592000, ["mo", "mes", "mês", "meses", "month", "months"]],
    ["yr", "ano", "time", 31536000, ["yr", "ano", "anos", "year", "years"]],
    // Data (base byte; KB/MB/GB/TB are decimal, KiB/MiB/GiB/TiB are binary)
    ["bit", "bit", "data", 0.125, ["bit", "bits"]],
    ["byte", "B", "data", 1, ["byte", "bytes", "octet", "octets"]],
    ["kb", "KB", "data", 1000, ["kb", "kilobyte", "kbyte", "quilobyte"]],
    ["mb", "MB", "data", 1000000, ["mb", "megabyte", "mbyte"]],
    ["gb", "GB", "data", 1000000000, ["gb", "gigabyte", "gbyte"]],
    ["tb", "TB", "data", 1000000000000, ["tb", "terabyte", "tbyte"]],
    ["kib", "KiB", "data", 1024, ["kib", "kibibyte"]],
    ["mib", "MiB", "data", 1048576, ["mib", "mebibyte"]],
    ["gib", "GiB", "data", 1073741824, ["gib", "gibibyte"]],
    ["tib", "TiB", "data", 1099511627776, ["tib", "tebibyte"]],
    // Speed (base metre per second)
    ["mps", "m/s", "speed", 1, ["m/s", "mps", "metrosporsegundo", "metrosporsegundos", "meterspersecond", "metrespersecond", "metrepersecond"]],
    ["kmh", "km/h", "speed", 0.2777777777777778, ["km/h", "kmh", "kph", "quilometrosporhora", "quilometroporhora", "kilometersperhour", "kilometresperhour"]],
    ["mph", "mph", "speed", 0.44704, ["mph", "milhasporhora", "milhaporhora", "milesperhour"]],
    ["kn", "kn", "speed", 0.5144444444444445, ["kn", "kt", "knot", "knots", "no", "nos"]],
    // Area (base square metre)
    ["mm2", "mm²", "area", 0.000001, ["mm2", "sqmm", "milimetrosquadrado", "squaremillimeter"]],
    ["cm2", "cm²", "area", 0.0001, ["cm2", "sqcm", "centimetrosquadrado", "squarecentimeter"]],
    ["m2", "m²", "area", 1, ["m2", "sqm", "metrosquadrado", "squaremeter", "squaremetre"]],
    ["km2", "km²", "area", 1000000, ["km2", "sqkm", "quilometrosquadrado", "squarekilometer"]],
    ["ha", "ha", "area", 10000, ["ha", "hectare"]],
    ["acre", "acre", "area", 4046.8564224, ["acre", "acres"]],
    ["ft2", "ft²", "area", 0.09290304, ["ft2", "sqft", "squarefoot", "squarefeet", "pesquadrado"]],
    ["in2", "in²", "area", 0.00064516, ["in2", "sqin", "squareinch", "squareinches", "polegadaquadrada"]],
    ["mi2", "mi²", "area", 2589988.110336, ["mi2", "sqmi", "squaremile", "milhaquadrada"]],
    // Energy (base joule)
    ["j", "J", "energy", 1, ["j", "joule"]],
    ["kj", "kJ", "energy", 1000, ["kj", "kilojoule", "quilojoule"]],
    ["cal", "cal", "energy", 4.184, ["cal", "caloria", "calorie"]],
    ["kcal", "kcal", "energy", 4184, ["kcal", "quilocaloria", "kilocalorie"]],
    ["wh", "Wh", "energy", 3600, ["wh", "watthora", "watthour"]],
    ["kwh", "kWh", "energy", 3600000, ["kwh", "quilowatthora", "kilowatthour"]],
    // Pressure (base pascal)
    ["pa", "Pa", "pressure", 1, ["pa", "pascal"]],
    ["kpa", "kPa", "pressure", 1000, ["kpa", "quilopascal", "kilopascal"]],
    ["bar", "bar", "pressure", 100000, ["bar", "bars"]],
    ["atm", "atm", "pressure", 101325, ["atm", "atmosfera", "atmosphere"]],
    ["psi", "psi", "pressure", 6894.757293168, ["psi"]],
    ["mmhg", "mmHg", "pressure", 133.322387415, ["mmhg"]],
    // Temperature (affine)
    ["c", "°C", "temp", 0, ["c", "celsius", "grauc", "grauscelsius", "grauscentigrados", "degc"]],
    ["f", "°F", "temp", 0, ["f", "fahrenheit", "grauf", "grausfahrenheit", "degf"]],
    ["k", "K", "temp", 0, ["k", "kelvin"]]
];

var UNITS = buildUnits();

var CONVERSION_RE = /^\s*([+-]?(?:\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?|[.,]\d+))\s*([^\s\d][\s\S]*?)\s*(?:->|=>|→|➜|➡|>|\bto\b|\bin\b|\bem\b|\bpara\b|\binto\b|\bas\b)\s*(.+?)\s*$/i;
var DECIMAL_INT_RE = /^[+-]?\d+$/;
var BASE_LITERAL_RE = /^([+-]?)(0[xX][0-9a-fA-F]+|0[bB][01]+|0[oO][0-7]+)$/;
var BASE_TARGET_RE = /^([+-]?(?:0[xX][0-9a-fA-F]+|0[bB][01]+|0[oO][0-7]+|\d+))\s+(?:(?:to|in|em|para|as|into|->|=>|→|➜|>)\s*)?(hex|hexadecimal|hexa|base\s*16|bin|binary|binario|base\s*2|oct|octal|base\s*8|dec|decimal|base\s*10)$/i;
var HEX_COLOR_RE = /^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/;
var RGB_RE = /^rgb\s*\(([^()]*)\)$/i;
var HSL_RE = /^hsl\s*\(([^()]*)\)$/i;

// ---------------------------------------------------------------------------
// Public API

function search(query, options) {
    var opts = normalizeOptions(options);
    var limit = opts.limit;
    if (limit <= 0) return [];

    var raw = queryText(query);
    if (!raw) return emptyQueryResults(opts, limit);
    var first = raw.charAt(0);

    if (first === ">") {
        if (!opts.commands) return [];
        return actionList(raw.slice(1).trim(), opts, limit);
    }
    if (first === ":") return colonQuery(raw, opts, limit);

    var english = opts.english;
    var results = utilityResults(raw, opts);
    if (results.length > limit) results.length = limit;

    var q = makeQuery(raw);
    var scored = [];
    var order = 0;
    var apps = opts.apps;
    var i;

    for (i = 0; i < apps.length; i++) {
        var app = apps[i];
        if (!isRecord(app)) continue;
        var appId = originalId(app.id);
        if (appId === null) continue;
        var appName = appDisplayName(app);
        var appExtras = appMatchExtras(app);
        var appScore = scoreFields(appName, appExtras, q, opts.fuzzy);
        if (appScore <= 0) continue;
        var favApp = isFavoriteApp(opts.favoriteSet, app);
        scored.push({
            score: appScore + 30 + (favApp ? 35 : 0),
            rank: 0,
            order: order++,
            result: makeAppResult(app, appId, appName, favApp, english)
        });
    }

    if (opts.commands) {
        var actions = opts.actions;
        for (i = 0; i < actions.length; i++) {
            var action = actions[i];
            if (!isRecord(action)) continue;
            var actionId = originalId(action.id);
            if (actionId === null) continue;
            var actionScore = scoreFields(actionDisplayName(action), actionMatchExtras(action), q, opts.fuzzy);
            if (actionScore <= 0) continue;
            var favAction = isFavoriteId(opts.favoriteSet, actionId);
            scored.push({
                score: actionScore + 10 + (favAction ? 35 : 0),
                rank: 2,
                order: order++,
                result: makeActionResult(action, actionId, favAction, english)
            });
        }
    }

    var windows = opts.windows;
    if (windows.length) {
        var appLookup = buildAppLookup(apps);
        for (i = 0; i < windows.length; i++) {
            var win = windows[i];
            if (!isRecord(win)) continue;
            var winId = originalId(win.id);
            if (winId === null) continue;
            var winTitle = windowDisplayName(win, english);
            var winScore = scoreFields(winTitle, windowMatchExtras(win), q, opts.fuzzy);
            if (winScore <= 0) continue;
            var favWindow = isFavoriteId(opts.favoriteSet, winId);
            var winApp = findWindowApp(appLookup, win);
            scored.push({
                score: winScore + 20 + (favWindow ? 35 : 0),
                rank: 1,
                order: order++,
                result: makeWindowResult(win, winId, winTitle, winApp, favWindow, english)
            });
        }
    }

    if (opts.emoji) {
        var index = resolveEmojiIndex(opts.emojis);
        var typedGlyph = glyphKey(raw);
        var rawKey = shortKey(raw);
        var hasEmojiQuery = false;
        for (i = 0; i < q.tokens.length; i++) {
            if (q.tokens[i].length >= 2) { hasEmojiQuery = true; break; }
        }
        var emojiHits = [];
        for (i = 0; i < index.length; i++) {
            var item = index[i];
            var emojiScore = scoreEmoji(item, q.norm, q.compact, q.tokens, rawKey, typedGlyph, opts.fuzzy);
            var glyphHit = typedGlyph && item.glyphKey === typedGlyph;
            if (glyphHit || (hasEmojiQuery && emojiScore >= GLOBAL_EMOJI_MIN)) {
                emojiHits.push({ score: emojiScore, order: i, item: item });
            }
        }
        emojiHits.sort(function (a, b) {
            if (b.score !== a.score) return b.score - a.score;
            return a.order - b.order;
        });
        var emojiCount = Math.min(emojiHits.length, GLOBAL_EMOJI_CAP);
        for (i = 0; i < emojiCount; i++) {
            scored.push({
                score: emojiHits[i].score,
                rank: 3,
                order: order++,
                result: makeEmojiResult(emojiHits[i].item, english)
            });
        }
    }

    scored.sort(compareScored);
    for (i = 0; i < scored.length && results.length < limit; i++) results.push(scored[i].result);

    if (opts.web !== "off" && results.length < limit) {
        results.push(makeWebResult(raw, WEB_PROVIDERS[opts.web], english));
    }
    return results;
}

// ---------------------------------------------------------------------------
// Options and safe text helpers

function normalizeOptions(options) {
    var source = options !== null && typeof options === "object" ? options : {};
    var favorites = [];
    if (typeof source.favorites === "string") favorites = [source.favorites];
    else favorites = toList(source.favorites);
    return {
        apps: toList(source.apps),
        actions: toList(source.actions),
        windows: toList(source.windows),
        favorites: favorites,
        emojis: toList(source.emojis),
        favoriteSet: buildFavoriteSet(favorites),
        solve: typeof source.solve === "function" ? source.solve : null,
        english: source.english === true,
        web: normalizeWeb(source.web),
        emoji: source.emoji !== false,
        calculations: source.calculations !== false,
        conversions: source.conversions !== false,
        commands: source.commands !== false,
        fuzzy: source.fuzzy !== false,
        limit: normalizeLimit(source.limit)
    };
}

function normalizeWeb(value) {
    if (typeof value !== "string") return "off";
    var key = value.replace(/^\s+|\s+$/g, "").toLowerCase();
    return WEB_PROVIDERS[key] ? key : "off";
}

function normalizeLimit(value) {
    if (value === undefined || value === null || value === "") return DEFAULT_LIMIT;
    var number = Math.floor(Number(value));
    if (!isFinite(number)) return DEFAULT_LIMIT;
    if (number < 0) return 0;
    if (number > MAX_LIMIT) return MAX_LIMIT;
    return number;
}

function toList(value) {
    if (value === undefined || value === null || typeof value === "string") return [];
    if (Array.isArray(value)) {
        return value.length > MAX_LIST ? value.slice(0, MAX_LIST) : value.slice();
    }
    if (typeof value !== "object") return [];
    var length = value.length;
    if (typeof length !== "number" || !isFinite(length) || length <= 0) return [];
    var count = Math.min(Math.floor(length), MAX_LIST);
    var out = [];
    for (var i = 0; i < count; i++) out.push(value[i]);
    return out;
}

function queryText(value) {
    var text = "";
    if (typeof value === "string") text = value;
    else if (typeof value === "number") { if (isFinite(value)) text = String(value); }
    else if (typeof value === "boolean") text = String(value);
    else return "";
    if (text.length > MAX_QUERY) text = text.slice(0, MAX_QUERY);
    return text.replace(/^\s+|\s+$/g, "");
}

function isRecord(value) {
    return value !== null && typeof value === "object" && !Array.isArray(value);
}

function rawText(value) {
    if (typeof value === "string") return value;
    if (typeof value === "number" && isFinite(value)) return String(value);
    if (typeof value === "boolean") return String(value);
    return "";
}

function cleanText(value) {
    return rawText(value).replace(/\s+/g, " ").replace(/^\s+|\s+$/g, "");
}

function truncateText(value, max) {
    var text = cleanText(value);
    if (text.length <= max) return text;
    if (max <= 1) return text.slice(0, Math.max(0, max));
    return text.slice(0, max - 1).replace(/\s+$/, "") + "…";
}

function fold(value) {
    var text = rawText(value).toLowerCase();
    if (!text) return "";
    if (typeof text.normalize === "function") {
        try { text = text.normalize("NFD").replace(/[\u0300-\u036f]/g, ""); } catch (error) { /* keep original */ }
    }
    return text
        .replace(/ß/g, "ss").replace(/ø/g, "o").replace(/ł/g, "l")
        .replace(/æ/g, "ae").replace(/œ/g, "oe").replace(/đ/g, "d");
}

// Lowercase, accent-folded, punctuation collapsed to single spaces. Keeps
// letters/digits of Latin, Greek, Cyrillic, CJK and Hangul; drops pictographs
// and emoji so "fogo 🔥" still searches "fogo".
var NORM_SEPARATORS_RE = /[^a-z0-9\u00c0-\u024f\u0370-\u1fff\u2c00-\ud7ff]+/g;

function normSearch(value) {
    var text = fold(value);
    if (!text) return "";
    text = text.replace(NORM_SEPARATORS_RE, " ");
    return text.replace(/^\s+|\s+$/g, "").replace(/\s+/g, " ");
}

function compactNorm(normalized) {
    return normalized.replace(/ /g, "");
}

function makeQuery(raw) {
    var norm = normSearch(raw);
    return {
        raw: raw,
        norm: norm,
        compact: compactNorm(norm),
        tokens: norm ? norm.split(" ") : []
    };
}

function label(key, english) {
    var entry = LABELS[key];
    return english ? entry.en : entry.pt;
}

function appendFavorite(subtitle, english) {
    var tag = label("favorite", english);
    return subtitle ? subtitle + " · " + tag : tag;
}

function originalId(value) {
    if (typeof value === "string") return value.replace(/^\s+|\s+$/g, "") ? value : null;
    if (typeof value === "number" && isFinite(value)) return value;
    return null;
}

// ---------------------------------------------------------------------------
// Favorites, app lookup and result builders

function addFavoriteKey(set, value) {
    if (typeof value === "string" && value) set[value] = true;
    else if (typeof value === "number" && isFinite(value)) set[String(value)] = true;
}

function buildFavoriteSet(favorites) {
    var set = Object.create(null);
    for (var i = 0; i < favorites.length; i++) {
        var item = favorites[i];
        if (typeof item === "string" || typeof item === "number") {
            addFavoriteKey(set, item);
        } else if (isRecord(item)) {
            addFavoriteKey(set, item.id);
            if (isRecord(item.entry)) addFavoriteKey(set, item.entry.id);
        }
    }
    return set;
}

function favoriteKeyMatch(set, value) {
    if (value === undefined || value === null) return false;
    var key = String(value);
    if (!key) return false;
    if (set[key] === true) return true;
    if (key.indexOf("app:") === 0 && set[key.slice(4)] === true) return true;
    if (set["app:" + key] === true) return true;
    return false;
}

function isFavoriteApp(set, app) {
    if (favoriteKeyMatch(set, app.id)) return true;
    return isRecord(app.entry) && favoriteKeyMatch(set, app.entry.id);
}

function isFavoriteId(set, id) {
    return set[String(id)] === true;
}

function lookupKeys(value) {
    var out = [];
    var text = cleanText(value);
    if (!text) return out;
    function add(key) {
        if (key && out.indexOf(key) < 0) out.push(key);
    }
    add(text);
    add(text.toLowerCase());
    var stripped = text.indexOf("app:") === 0 ? text.slice(4) : text;
    add(stripped);
    add(stripped.toLowerCase());
    var noDesktop = stripped.replace(/\.desktop$/i, "");
    add(noDesktop);
    add(noDesktop.toLowerCase());
    return out;
}

function buildAppLookup(apps) {
    var map = Object.create(null);
    for (var i = 0; i < apps.length; i++) {
        var app = apps[i];
        if (!isRecord(app)) continue;
        var entry = isRecord(app.entry) ? app.entry : null;
        var sources = [app.id];
        if (entry) sources.push(entry.id, entry.startupWMClass, entry.startup_wm_class);
        for (var s = 0; s < sources.length; s++) {
            var keys = lookupKeys(sources[s]);
            for (var k = 0; k < keys.length; k++) {
                if (!(keys[k] in map)) map[keys[k]] = app;
            }
        }
        var nameKey = "name:" + fold(app.name);
        if (cleanText(app.name) && !(nameKey in map)) map[nameKey] = app;
    }
    return map;
}

function findWindowApp(lookup, win) {
    if (!lookup) return null;
    var sources = [win.appId, win.name];
    for (var s = 0; s < sources.length; s++) {
        var keys = lookupKeys(sources[s]);
        for (var k = 0; k < keys.length; k++) {
            if (keys[k] in lookup) return lookup[keys[k]];
        }
    }
    var fallback = "name:" + fold(win.name);
    if (cleanText(win.name) && fallback in lookup) return lookup[fallback];
    return null;
}

function appendField(out, value, depth) {
    if (value === undefined || value === null) return;
    if (typeof value === "string") {
        if (value) out.push(value.length > MAX_FIELD ? value.slice(0, MAX_FIELD) : value);
        return;
    }
    if (typeof value === "number" && isFinite(value)) { out.push(String(value)); return; }
    if (typeof value === "object" && depth < 2) {
        var length = value.length;
        if (typeof length === "number" && isFinite(length) && length > 0) {
            var count = Math.min(Math.floor(length), 200);
            for (var i = 0; i < count; i++) appendField(out, value[i], depth + 1);
        }
    }
}

function appDisplayName(app) {
    var entry = isRecord(app.entry) ? app.entry : null;
    var name = cleanText(app.name) || (entry ? cleanText(entry.name) : "");
    if (!name) name = cleanText(app.id) || "app";
    return truncateText(name, MAX_NAME);
}

function appSubtitle(app, entry, english) {
    var text = "";
    if (entry) {
        var generic = cleanText(entry.genericName);
        if (generic) text = truncateText(generic, MAX_SUBTITLE);
        else {
            var comment = cleanText(entry.comment);
            if (comment) text = truncateText(comment, MAX_SUBTITLE);
        }
    }
    if (!text) text = label("app", english);
    return text;
}

function appMatchExtras(app) {
    var out = [];
    appendField(out, app.id, 0);
    var entry = isRecord(app.entry) ? app.entry : null;
    if (entry) {
        appendField(out, entry.id, 0);
        appendField(out, entry.name, 0);
        appendField(out, entry.genericName, 0);
        appendField(out, entry.comment, 0);
        appendField(out, entry.keywords, 0);
        appendField(out, entry.categories, 0);
    }
    return out;
}

function makeAppResult(app, id, displayName, favorite, english) {
    var entry = app.entry;
    var hasEntry = entry !== undefined && entry !== null;
    var subtitle = appSubtitle(app, isRecord(entry) ? entry : null, english);
    if (favorite) subtitle = appendFavorite(subtitle, english);
    var symbol = cleanText(app.symbol);
    var result = {
        id: id,
        name: displayName,
        subtitle: subtitle,
        symbol: symbol ? truncateText(symbol, 40) : "apps",
        kind: "app",
        text: "",
        favorite: favorite
    };
    if (hasEntry) result.entry = entry;
    return result;
}

function emptyQueryResults(opts, limit) {
    var out = [];
    var apps = opts.apps;
    for (var i = 0; i < apps.length && out.length < limit; i++) {
        var app = apps[i];
        if (!isRecord(app)) continue;
        var id = originalId(app.id);
        if (id === null) continue;
        out.push(makeAppResult(app, id, appDisplayName(app), isFavoriteApp(opts.favoriteSet, app), opts.english));
    }
    return out;
}

function actionDisplayName(action) {
    var name = cleanText(action.name) || cleanText(action.id) || "action";
    return truncateText(name, MAX_NAME);
}

function actionMatchExtras(action) {
    var out = [];
    appendField(out, action.id, 0);
    appendField(out, action.subtitle, 0);
    appendField(out, action.detail, 0);
    appendField(out, action.description, 0);
    appendField(out, action.hint, 0);
    appendField(out, action.keywords, 0);
    if (isRecord(action.entry)) {
        appendField(out, action.entry.name, 0);
        appendField(out, action.entry.comment, 0);
    }
    return out;
}

function makeActionResult(action, id, favorite, english) {
    var base = cleanText(action.subtitle) || cleanText(action.detail) ||
        cleanText(action.description) || cleanText(action.hint);
    if (base) base = truncateText(base, MAX_SUBTITLE);
    else base = label("action", english);
    if (favorite) base = appendFavorite(base, english);
    var symbol = cleanText(action.symbol);
    var result = {
        id: id,
        name: actionDisplayName(action),
        subtitle: base,
        symbol: symbol ? truncateText(symbol, 40) : "bolt",
        kind: "action",
        text: "",
        favorite: favorite
    };
    if (action.entry !== undefined && action.entry !== null) result.entry = action.entry;
    return result;
}

function actionList(term, opts, limit) {
    var actions = opts.actions;
    var out = [];
    var i, action, id;
    if (!actions.length) return out;

    if (!term) {
        for (i = 0; i < actions.length && out.length < limit; i++) {
            action = actions[i];
            if (!isRecord(action)) continue;
            id = originalId(action.id);
            if (id === null) continue;
            out.push(makeActionResult(action, id, isFavoriteId(opts.favoriteSet, id), opts.english));
        }
        return out;
    }

    var q = makeQuery(term);
    var scored = [];
    var order = 0;
    for (i = 0; i < actions.length; i++) {
        action = actions[i];
        if (!isRecord(action)) continue;
        id = originalId(action.id);
        if (id === null) continue;
        var score = scoreFields(actionDisplayName(action), actionMatchExtras(action), q, opts.fuzzy);
        if (score <= 0) continue;
        var favorite = isFavoriteId(opts.favoriteSet, id);
        scored.push({
            score: score + (favorite ? 35 : 0),
            rank: 0,
            order: order++,
            result: makeActionResult(action, id, favorite, opts.english)
        });
    }
    scored.sort(compareScored);
    for (i = 0; i < scored.length && out.length < limit; i++) out.push(scored[i].result);
    return out;
}

function windowDisplayName(win, english) {
    var name = cleanText(win.title) || cleanText(win.name) || cleanText(win.appId) || label("windowName", english);
    return truncateText(name, MAX_NAME);
}

function windowMatchExtras(win) {
    var out = [];
    appendField(out, win.appId, 0);
    appendField(out, win.name, 0);
    return out;
}

function makeWindowResult(win, id, displayName, app, favorite, english) {
    var entry = app && app.entry !== undefined && app.entry !== null ? app.entry : null;
    var appName = app ? appDisplayName(app) : (cleanText(win.name) || cleanText(win.appId));
    var subtitle = label("window", english);
    if (appName) subtitle += " · " + truncateText(appName, 50);
    if (favorite) subtitle = appendFavorite(subtitle, english);
    var result = {
        id: id,
        name: displayName,
        subtitle: subtitle,
        symbol: "web_asset",
        kind: "window",
        text: "",
        favorite: favorite
    };
    if (entry !== null) result.entry = entry;
    return result;
}

// ---------------------------------------------------------------------------
// Text scoring (apps, actions, windows)

function wordStartIndex(haystack, needle) {
    if (!needle) return -1;
    var from = 0;
    var last = haystack.length - needle.length;
    while (from <= last) {
        var index = haystack.indexOf(needle, from);
        if (index < 0) return -1;
        if (index === 0 || haystack.charAt(index - 1) === " ") return index;
        from = index + 1;
    }
    return -1;
}

// 0..1 quality for a subsequence of `needle` in `haystack` (compacted text).
function subsequenceScore(haystack, needle) {
    if (!needle || needle.length < 2 || !haystack || needle.length > haystack.length) return 0;
    var hi = 0;
    var first = -1;
    var last = -1;
    var prev = -2;
    var run = 0;
    var maxRun = 0;
    var boundaryHits = 0;
    for (var ni = 0; ni < needle.length; ni++) {
        var ch = needle.charAt(ni);
        var found = -1;
        while (hi < haystack.length) {
            if (haystack.charAt(hi) === ch) { found = hi; hi++; break; }
            hi++;
        }
        if (found < 0) return 0;
        if (first < 0) first = found;
        last = found;
        if (found === prev + 1) {
            run++;
            if (run > maxRun) maxRun = run;
        } else {
            run = 1;
            if (run > maxRun) maxRun = run;
        }
        if (found === 0 || haystack.charAt(found - 1) === " ") boundaryHits++;
        prev = found;
    }
    var span = last - first + 1;
    var density = needle.length / span;
    var boundaryRatio = boundaryHits / needle.length;
    var runRatio = maxRun / needle.length;
    var quality = density * 0.6 + boundaryRatio * 0.25 + runRatio * 0.15;
    if (quality < 0.1) quality = 0.1;
    if (quality > 1) quality = 1;
    return quality;
}

function oneEditApart(a, b) {
    var la = a.length;
    var lb = b.length;
    if (Math.abs(la - lb) > 1) return false;
    var i = 0;
    var j = 0;
    var edits = 0;
    while (i < la && j < lb) {
        if (a.charAt(i) === b.charAt(j)) { i++; j++; continue; }
        edits++;
        if (edits > 1) return false;
        if (la > lb) i++;
        else if (lb > la) j++;
        else { i++; j++; }
    }
    if (i < la || j < lb) edits++;
    return edits <= 1;
}

function typoScore(token, nameNorm, allNorm) {
    if (token.length < 4 || /^[0-9]+$/.test(token)) return 0;
    var words = nameNorm.split(" ");
    for (var i = 0; i < words.length; i++) {
        if (words[i].length >= 4 && oneEditApart(token, words[i])) return 34;
    }
    words = allNorm.split(" ");
    for (var k = 0; k < words.length; k++) {
        if (words[k].length >= 4 && oneEditApart(token, words[k])) return 24;
    }
    return 0;
}

// Weighted lexical score, 0 means no match. Exact name 1000, prefix ~880,
// word start 820, substring 700, compact 880/760/650, extras 440..640,
// token matches ~300..600 and fuzzy/typo ~100..430.
function scoreFields(name, extras, q, fuzzy) {
    var qNorm = q.norm;
    if (!qNorm) return 0;
    var qTokens = q.tokens;
    var qCompact = q.compact;
    var nameNorm = normSearch(name);
    if (!nameNorm) return 0;
    var nameCompact = compactNorm(nameNorm);

    var extraList = [];
    var extraCompacts = [];
    var allNorm = nameNorm;
    var allCompact = nameCompact;
    if (extras && extras.length) {
        for (var x = 0; x < extras.length; x++) {
            var extraNorm = normSearch(extras[x]);
            if (!extraNorm) continue;
            var extraCompact = compactNorm(extraNorm);
            extraList.push(extraNorm);
            extraCompacts.push(extraCompact);
            allNorm += " " + extraNorm;
            allCompact += " " + extraCompact;
        }
    }

    var best = 0;
    if (nameNorm === qNorm) best = 1000;
    else if (nameNorm.indexOf(qNorm) === 0) best = 880 - Math.min(40, Math.floor((nameNorm.length - qNorm.length) * 0.5));
    else if (wordStartIndex(nameNorm, qNorm) >= 0) best = 820;
    else if (nameNorm.indexOf(qNorm) >= 0) best = 700;
    else if (qCompact.length >= 2 && qCompact === nameCompact) best = 880;
    else if (qCompact.length >= 2 && nameCompact.indexOf(qCompact) === 0) best = 760;
    else if (qCompact.length >= 2 && nameCompact.indexOf(qCompact) >= 0) best = 650;

    if (best < 640) {
        for (var e = 0; e < extraList.length; e++) {
            var ex = extraList[e];
            var exCompact = extraCompacts[e];
            var s = 0;
            if (ex === qNorm) s = 640;
            else if (ex.indexOf(qNorm) === 0) s = 560 - Math.min(30, ex.length - qNorm.length);
            else if (wordStartIndex(ex, qNorm) >= 0) s = 520;
            else if (ex.indexOf(qNorm) >= 0) s = 470;
            else if (qCompact.length >= 2 && exCompact === qCompact) s = 560;
            else if (qCompact.length >= 2 && exCompact.indexOf(qCompact) === 0) s = 500;
            else if (qCompact.length >= 2 && exCompact.indexOf(qCompact) >= 0) s = 440;
            if (s > best) best = s;
        }
    }

    if (qTokens.length > 0 && best < 800) {
        var everyToken = true;
        var inNameAll = true;
        var total = 0;
        for (var t = 0; t < qTokens.length; t++) {
            var tok = qTokens[t];
            var ts = 0;
            if (nameNorm.indexOf(tok) >= 0 || (tok.length >= 3 && nameCompact.indexOf(tok) >= 0)) {
                ts = wordStartIndex(nameNorm, tok) >= 0 ? 80 : 70;
            } else if (allNorm.indexOf(tok) >= 0 || (tok.length >= 3 && allCompact.indexOf(tok) >= 0)) {
                ts = 62;
                inNameAll = false;
            } else if (fuzzy) {
                var fs = 0;
                if (tok.length >= 2) fs = subsequenceScore(nameCompact, tok) * 55;
                if (fs < 24) {
                    // Fuzzy subsequences run per field, never across concatenated fields.
                    var fe = 0;
                    for (var ec = 0; ec < extraCompacts.length; ec++) {
                        var fv = subsequenceScore(extraCompacts[ec], tok) * 42;
                        if (fv > fe) fe = fv;
                    }
                    if (fe > fs) { fs = fe; inNameAll = false; }
                }
                if (fs <= 0) {
                    fs = typoScore(tok, nameNorm, allNorm);
                    if (fs > 0) inNameAll = false;
                }
                if (fs <= 0) { everyToken = false; break; }
                ts = fs;
            } else {
                everyToken = false;
                break;
            }
            total += ts;
        }
        if (everyToken) {
            var average = total / qTokens.length;
            var tokenScore = Math.round(average * 6.5 + (inNameAll ? 80 : 0) + (qTokens.length > 1 ? 40 : 0));
            if (tokenScore > best) best = tokenScore;
        }
    }
    return best;
}

function compareScored(a, b) {
    if (b.score !== a.score) return b.score - a.score;
    if (a.rank !== b.rank) return a.rank - b.rank;
    return a.order - b.order;
}

// ---------------------------------------------------------------------------
// Calculations

function scalarResultText(value) {
    if (typeof value === "string") return value.replace(/^\s+|\s+$/g, "");
    if (typeof value === "number" && isFinite(value)) return String(value);
    return "";
}

function makeCalculationResult(raw, opts) {
    var output;
    try {
        output = opts.solve(raw);
    } catch (error) {
        return null;
    }
    var value = scalarResultText(output);
    if (!value && isRecord(output)) {
        value = scalarResultText(output.text);
        if (!value) value = scalarResultText(output.value);
        if (!value) value = scalarResultText(output.result);
        if (!value) value = scalarResultText(output.answer);
    }
    if (!value) return null;
    return {
        id: "calc:" + truncateText(raw, 200),
        name: value,
        subtitle: label("calc", opts.english) + " · " + truncateText(raw, 80),
        symbol: "calculate",
        kind: "copy",
        text: value
    };
}

// ---------------------------------------------------------------------------
// Unit conversions (offline)

function buildUnits() {
    var table = Object.create(null);
    for (var i = 0; i < UNIT_ROWS.length; i++) {
        var row = UNIT_ROWS[i];
        var unit = { id: row[0], symbol: row[1], enSymbol: ENGLISH_UNIT_SYMBOLS[row[0]] || row[1], dim: row[2], factor: row[3] };
        for (var a = 4; a < row.length; a++) {
            var aliases = row[a];
            for (var j = 0; j < aliases.length; j++) {
                var key = unitKey(aliases[j]);
                if (key && !(key in table)) table[key] = unit;
            }
        }
    }
    return table;
}

function unitKey(value) {
    var text = fold(value);
    if (!text) return "";
    text = text.replace(/[º°]/g, "").replace(/²/g, "2").replace(/³/g, "3").replace(/\^/g, "");
    text = text.replace(/[.\s]+/g, "");
    return text;
}

function resolveUnit(value) {
    var key = unitKey(value);
    if (!key) return null;
    if (key in UNITS) return UNITS[key];
    if (key.length > 2 && key.charAt(key.length - 1) === "s") {
        var singular = key.slice(0, key.length - 1);
        if (singular in UNITS) return UNITS[singular];
    }
    return null;
}

function parseLocaleNumber(text) {
    var s = rawText(text).replace(/^\s+|\s+$/g, "");
    if (!s) return null;
    var negative = false;
    if (s.charAt(0) === "+") s = s.slice(1);
    else if (s.charAt(0) === "-") { negative = true; s = s.slice(1); }
    var hasDot = s.indexOf(".") >= 0;
    var hasComma = s.indexOf(",") >= 0;
    if (hasDot && hasComma) {
        if (s.lastIndexOf(",") > s.lastIndexOf(".")) s = s.replace(/\./g, "").replace(/,/g, ".");
        else s = s.replace(/,/g, "");
    } else if (hasComma) {
        if (s.indexOf(",", s.indexOf(",") + 1) >= 0) return null;
        s = s.replace(",", ".");
    }
    if (!/^(?:\d+(?:\.\d+)?|\.\d+)$/.test(s)) return null;
    var number = Number(s);
    if (!isFinite(number)) return null;
    return negative ? -number : number;
}

function convertTemperature(value, from, to) {
    if (from.id === to.id) return value;
    var celsius;
    if (from.id === "c") celsius = value;
    else if (from.id === "f") celsius = (value - 32) * 5 / 9;
    else celsius = value - 273.15;
    if (to.id === "c") return celsius;
    if (to.id === "f") return celsius * 9 / 5 + 32;
    return celsius + 273.15;
}

function convertValue(value, from, to) {
    if (!from || !to || from.dim !== to.dim) return null;
    if (from.dim === "temp") return convertTemperature(value, from, to);
    return (value * from.factor) / to.factor;
}

function formatMeasure(value) {
    if (!isFinite(value)) return "";
    if (Math.abs(value) < 1e-12) return "0";
    var rounded = Number(value.toPrecision(6));
    if (!isFinite(rounded)) return "";
    if (Math.abs(rounded) < 1e-12) return "0";
    var text = String(rounded);
    if (text === "-0") return "0";
    return text;
}

function makeConversionResult(raw, opts) {
    var match = CONVERSION_RE.exec(raw);
    if (!match) return null;
    var value = parseLocaleNumber(match[1]);
    if (value === null) return null;
    var source = resolveUnit(match[2]);
    if (!source) return null;
    var targetText = match[3].replace(/[.!?;]+$/, "").replace(/^\s+|\s+$/g, "");
    var target = resolveUnit(targetText);
    if (!target) return null;
    var converted = convertValue(value, source, target);
    if (converted === null || !isFinite(converted)) return null;
    var formatted = formatMeasure(converted);
    if (!formatted) return null;
    var text = formatted + " " + (opts.english ? target.enSymbol : target.symbol);
    return {
        id: "conv:" + String(value) + ":" + source.id + ">" + target.id,
        name: text,
        subtitle: label("conversion", opts.english) + " · " + truncateText(raw, 80),
        symbol: "swap_horiz",
        kind: "copy",
        text: text
    };
}

// ---------------------------------------------------------------------------
// Numbers, bases and colors

function parseBaseNumber(text) {
    var s = rawText(text).replace(/^\s+|\s+$/g, "");
    if (!s) return null;
    var negative = false;
    if (s.charAt(0) === "+") s = s.slice(1);
    else if (s.charAt(0) === "-") { negative = true; s = s.slice(1); }
    var base = 10;
    var digits = s;
    var prefix = s.slice(0, 2).toLowerCase();
    if (prefix === "0x") { base = 16; digits = s.slice(2); }
    else if (prefix === "0b") { base = 2; digits = s.slice(2); }
    else if (prefix === "0o") { base = 8; digits = s.slice(2); }
    if (!digits) return null;
    if (base === 16 && !/^[0-9a-fA-F]+$/.test(digits)) return null;
    if (base === 2 && !/^[01]+$/.test(digits)) return null;
    if (base === 8 && !/^[0-7]+$/.test(digits)) return null;
    if (base === 10 && !/^[0-9]+$/.test(digits)) return null;
    var number = parseInt(digits, base);
    if (!isFinite(number) || number > MAX_SAFE) return null;
    return negative ? -number : number;
}

function formatBase(number, base) {
    var negative = number < 0;
    var abs = Math.abs(number);
    var body;
    if (base === 16) body = "0x" + abs.toString(16).toUpperCase();
    else if (base === 2) body = "0b" + abs.toString(2);
    else if (base === 8) body = "0o" + abs.toString(8);
    else body = String(abs);
    return (negative && abs !== 0 ? "-" : "") + body;
}

function baseKeyFromNumber(base) {
    if (base === 16) return "hex";
    if (base === 2) return "bin";
    if (base === 8) return "oct";
    return "dec";
}

function numberFromAlias(alias) {
    var key = fold(alias).replace(/\s+/g, "");
    if (key === "hex" || key === "hexadecimal" || key === "hexa" || key === "base16") return 16;
    if (key === "bin" || key === "binary" || key === "binario" || key === "base2") return 2;
    if (key === "oct" || key === "octal" || key === "base8") return 8;
    if (key === "dec" || key === "decimal" || key === "base10") return 10;
    return 0;
}

function makeNumberResult(number, base, sourceText, english) {
    var formatted = formatBase(number, base);
    var key = baseKeyFromNumber(base);
    var baseLabel = BASE_LABELS[key];
    return {
        id: "num:" + key + ":" + String(number),
        name: formatted,
        subtitle: (english ? baseLabel.en : baseLabel.pt) + " · " + truncateText(sourceText, 50),
        symbol: "numbers",
        kind: "copy",
        text: formatted
    };
}

function hexToRgb(hex) {
    var h = hex;
    if (h.length === 3) h = h.charAt(0) + h.charAt(0) + h.charAt(1) + h.charAt(1) + h.charAt(2) + h.charAt(2);
    if (h.length !== 6 || !/^[0-9a-fA-F]{6}$/.test(h)) return null;
    return { r: parseInt(h.slice(0, 2), 16), g: parseInt(h.slice(2, 4), 16), b: parseInt(h.slice(4, 6), 16) };
}

function hexByte(value) {
    var text = value.toString(16);
    return text.length < 2 ? "0" + text : text;
}

function rgbToHex(rgb) {
    return "#" + hexByte(rgb.r) + hexByte(rgb.g) + hexByte(rgb.b);
}

function rgbToHsl(rgb) {
    var r = rgb.r / 255;
    var g = rgb.g / 255;
    var b = rgb.b / 255;
    var max = Math.max(r, g, b);
    var min = Math.min(r, g, b);
    var h = 0;
    var s = 0;
    var l = (max + min) / 2;
    var d = max - min;
    if (d !== 0) {
        s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
        if (max === r) h = (g - b) / d + (g < b ? 6 : 0);
        else if (max === g) h = (b - r) / d + 2;
        else h = (r - g) / d + 4;
        h *= 60;
    }
    return { h: Math.round(h) % 360, s: Math.round(s * 100), l: Math.round(l * 100) };
}

function parseRgbArgs(body) {
    var parts = rawText(body).replace(/^\s+|\s+$/g, "").split(/[\s,]+/);
    if (parts.length !== 3) return null;
    var out = [];
    for (var i = 0; i < 3; i++) {
        if (!/^\d{1,3}$/.test(parts[i])) return null;
        var value = Number(parts[i]);
        if (value < 0 || value > 255) return null;
        out.push(value);
    }
    return { r: out[0], g: out[1], b: out[2] };
}

function parsePercentToken(token) {
    var s = rawText(token);
    if (s.charAt(s.length - 1) === "%") s = s.slice(0, s.length - 1);
    if (!/^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$/.test(s)) return null;
    return Number(s);
}

function parseHslArgs(body) {
    var parts = rawText(body).replace(/^\s+|\s+$/g, "").split(/[\s,]+/);
    if (parts.length !== 3) return null;
    var hueText = parts[0].replace(/deg$/i, "");
    if (!/^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$/.test(hueText)) return null;
    var hue = Number(hueText);
    var sat = parsePercentToken(parts[1]);
    var light = parsePercentToken(parts[2]);
    if (!isFinite(hue) || sat === null || light === null) return null;
    if (sat < 0 || sat > 100 || light < 0 || light > 100) return null;
    hue = ((hue % 360) + 360) % 360;
    sat = sat / 100;
    light = light / 100;
    var c = (1 - Math.abs(2 * light - 1)) * sat;
    var hp = hue / 60;
    var x = c * (1 - Math.abs((hp % 2) - 1));
    var r1 = 0;
    var g1 = 0;
    var b1 = 0;
    if (hp < 1) { r1 = c; g1 = x; }
    else if (hp < 2) { r1 = x; g1 = c; }
    else if (hp < 3) { g1 = c; b1 = x; }
    else if (hp < 4) { g1 = x; b1 = c; }
    else if (hp < 5) { r1 = x; b1 = c; }
    else { r1 = c; b1 = x; }
    var m = light - c / 2;
    return {
        r: Math.round((r1 + m) * 255),
        g: Math.round((g1 + m) * 255),
        b: Math.round((b1 + m) * 255)
    };
}

function makeColorResult(format, rgb, hex, english) {
    var value;
    if (format === "hex") value = hex;
    else if (format === "rgb") value = "rgb(" + rgb.r + ", " + rgb.g + ", " + rgb.b + ")";
    else {
        var hsl = rgbToHsl(rgb);
        value = "hsl(" + hsl.h + ", " + hsl.s + "%, " + hsl.l + "%)";
    }
    return {
        id: "color:" + format + ":" + hex,
        name: value,
        subtitle: label("color", english) + " · " + format.toUpperCase(),
        symbol: "palette",
        kind: "copy",
        text: value
    };
}

function colorResults(rgb, sourceKind, english) {
    var hex = rgbToHex(rgb);
    var formats = sourceKind === "hex" ? ["rgb", "hsl"] : (sourceKind === "rgb" ? ["hex", "hsl"] : ["hex", "rgb"]);
    var out = [];
    for (var i = 0; i < formats.length; i++) out.push(makeColorResult(formats[i], rgb, hex, english));
    return out;
}

function numberAndColorResults(raw, english) {
    var source = raw.replace(/^\s+|\s+$/g, "");
    var match;

    match = HEX_COLOR_RE.exec(source);
    if (match) {
        var hexRgb = hexToRgb(match[1]);
        if (!hexRgb) return [];
        return colorResults(hexRgb, "hex", english);
    }
    match = RGB_RE.exec(source);
    if (match) {
        var rgb = parseRgbArgs(match[1]);
        if (!rgb) return [];
        return colorResults(rgb, "rgb", english);
    }
    match = HSL_RE.exec(source);
    if (match) {
        var hslRgb = parseHslArgs(match[1]);
        if (!hslRgb) return [];
        return colorResults(hslRgb, "hsl", english);
    }

    var folded = fold(source);
    match = BASE_TARGET_RE.exec(folded);
    if (match) {
        var targetValue = parseBaseNumber(match[1]);
        if (targetValue === null) return [];
        var targetBase = numberFromAlias(match[2]);
        if (!targetBase) return [];
        return [makeNumberResult(targetValue, targetBase, source, english)];
    }

    match = BASE_LITERAL_RE.exec(source);
    if (match) {
        var literalValue = parseBaseNumber(source);
        if (literalValue === null) return [];
        var marker = match[2].charAt(1).toLowerCase();
        var sourceBase = marker === "x" ? 16 : (marker === "b" ? 2 : 8);
        var order = [10, 16, 2, 8];
        var out = [];
        for (var i = 0; i < order.length; i++) {
            if (order[i] === sourceBase) continue;
            out.push(makeNumberResult(literalValue, order[i], source, english));
        }
        return out;
    }

    if (DECIMAL_INT_RE.test(source) && source.length <= 16) {
        var decimal = parseBaseNumber(source);
        if (decimal === null) return [];
        var bases = [16, 2, 8];
        var results = [];
        for (var k = 0; k < bases.length; k++) results.push(makeNumberResult(decimal, bases[k], source, english));
        return results;
    }
    return [];
}

function utilityResults(raw, opts) {
    var out = [];
    if (opts.calculations && opts.solve) {
        var calc = makeCalculationResult(raw, opts);
        if (calc) out.push(calc);
    }
    if (opts.conversions) {
        var converted = makeConversionResult(raw, opts);
        if (converted) out.push(converted);
        else {
            var numeric = numberAndColorResults(raw, opts.english);
            for (var i = 0; i < numeric.length; i++) out.push(numeric[i]);
        }
    }
    return out;
}

// ---------------------------------------------------------------------------
// Emoji index

function splitEmojiField(field) {
    var text = rawText(field);
    if (!text) return [];
    var parts = text.split("|");
    var out = [];
    for (var i = 0; i < parts.length; i++) {
        var part = parts[i].replace(/^\s+|\s+$/g, "");
        if (part) out.push(part);
    }
    return out;
}

function splitShortcodes(value) {
    var out = [];
    if (Array.isArray(value)) {
        for (var i = 0; i < value.length; i++) {
            var nested = splitShortcodes(value[i]);
            for (var n = 0; n < nested.length; n++) out.push(nested[n]);
        }
        return out;
    }
    var text = rawText(value);
    if (!text) return out;
    var parts = text.split(/[|,;]+/);
    for (var p = 0; p < parts.length; p++) {
        var part = parts[p].replace(/^\s+|\s+$/g, "");
        if (part) out.push(part);
    }
    return out;
}

// Variant-selector-insensitive glyph key; ZWJ sequences stay distinct.
function glyphKey(value) {
    var text = rawText(value);
    if (!text) return "";
    return text.replace(/[\uFE0E\uFE0F]/g, "").replace(/\s+/g, "");
}

// Shortcode lookup key: folded, trimmed, without spaces/underscores/hyphens.
function shortKey(value) {
    var text = fold(value);
    if (!text) return "";
    return text.replace(/[\s_\-:]+/g, "");
}

function buildEmojiItem(char, enField, ptField, shortField, category, isCustom) {
    var glyph = rawText(char).replace(/^\s+|\s+$/g, "");
    if (!glyph) return null;
    var enParts = splitEmojiField(enField);
    var ptParts = splitEmojiField(ptField);
    var enName = enParts.length ? enParts[0] : "";
    var ptName = ptParts.length ? ptParts[0] : "";
    if (!enName) enName = ptName;
    if (!ptName) ptName = enName;

    var nameNorms = [];
    var nameCompacts = [];
    var kwNorms = [];
    var kwCompacts = [];
    var seen = Object.create(null);
    var rawKeywords = enParts.slice(1).concat(ptParts.slice(1));

    function addName(value) {
        var norm = normSearch(value);
        if (!norm || seen["n:" + norm]) return;
        seen["n:" + norm] = true;
        nameNorms.push(norm);
        nameCompacts.push(compactNorm(norm));
    }
    function addKeyword(value) {
        var norm = normSearch(value);
        if (!norm || seen["n:" + norm] || seen["k:" + norm]) return;
        seen["k:" + norm] = true;
        kwNorms.push(norm);
        kwCompacts.push(compactNorm(norm));
    }
    addName(enName);
    addName(ptName);
    for (var k = 0; k < rawKeywords.length; k++) addKeyword(rawKeywords[k]);

    var shortcuts = splitShortcodes(shortField);
    var shortKeys = [];
    var shortSeen = Object.create(null);
    for (var s = 0; s < shortcuts.length; s++) {
        var rawShort = fold(shortcuts[s]);
        if (!rawShort) continue;
        var key = shortKey(rawShort);
        if (key && !shortSeen[key]) { shortSeen[key] = true; shortKeys.push(key); }
    }

    var words = [];
    var wordSeen = Object.create(null);
    var wordSource = nameNorms.concat(kwNorms);
    for (var w = 0; w < wordSource.length; w++) {
        var pieces = wordSource[w].split(" ");
        for (var p = 0; p < pieces.length; p++) {
            var piece = pieces[p];
            if (piece.length >= 4 && !wordSeen[piece]) { wordSeen[piece] = true; words.push(piece); }
        }
    }

    var cat = rawText(category).replace(/^\s+|\s+$/g, "");
    return {
        glyph: glyph,
        glyphKey: glyphKey(glyph),
        enName: enName,
        ptName: ptName,
        category: cat,
        nameNorms: nameNorms,
        nameCompacts: nameCompacts,
        kwNorms: kwNorms,
        kwCompacts: kwCompacts,
        shortKeys: shortKeys,
        words: words,
        namesNormJoined: nameNorms.join(" "),
        allNormJoined: nameNorms.concat(kwNorms).join(" "),
        namesCompactJoined: nameCompacts.join("|"),
        allCompactJoined: nameCompacts.concat(kwCompacts).join("|"),
        isCustom: isCustom === true
    };
}

function buildEmojiBase() {
    var out = [];
    for (var i = 0; i < EMOJI_DATA.length; i++) {
        var row = EMOJI_DATA[i];
        var item = buildEmojiItem(row[0], row[1], row[2], row[3], row[4], false);
        if (item && item.glyphKey) out.push(item);
    }
    return out;
}

function firstText() {
    for (var i = 0; i < arguments.length; i++) {
        var value = arguments[i];
        if (typeof value === "string" && value.replace(/^\s+|\s+$/g, "")) return value;
    }
    return "";
}

function collectTexts(out, value) {
    if (value === undefined || value === null) return;
    if (Array.isArray(value)) {
        for (var i = 0; i < value.length; i++) collectTexts(out, value[i]);
        return;
    }
    if (typeof value !== "string") return;
    var parts = value.split(/[|,;]+/);
    for (var p = 0; p < parts.length; p++) {
        var part = parts[p].replace(/^\s+|\s+$/g, "");
        if (part) out.push(part);
    }
}

function joinEmojiField(name, keywords) {
    var parts = [];
    if (name) parts.push(name);
    for (var i = 0; i < keywords.length; i++) parts.push(keywords[i]);
    return parts.join("|");
}

function normalizeCustomEmoji(raw) {
    if (raw === undefined || raw === null) return null;
    var char = "";
    var enName = "";
    var ptName = "";
    var enKeywords = [];
    var ptKeywords = [];
    var shortcodes = [];
    var category = "";
    if (typeof raw === "string") {
        char = raw;
    } else if (typeof raw === "object" && !Array.isArray(raw)) {
        char = firstText(raw.char, raw.emoji, raw.symbol, raw.glyph, raw.text);
        enName = firstText(raw.en, raw.enName, raw.english, raw.name, raw.label);
        ptName = firstText(raw.pt, raw.ptName, raw.portuguese, raw.name, raw.label, raw.en, raw.enName);
        collectTexts(enKeywords, raw.enKeywords);
        collectTexts(enKeywords, raw.keywords);
        collectTexts(enKeywords, raw.tags);
        collectTexts(enKeywords, raw.names);
        collectTexts(ptKeywords, raw.ptKeywords);
        collectTexts(ptKeywords, raw.keywords);
        collectTexts(ptKeywords, raw.tags);
        collectTexts(ptKeywords, raw.names);
        collectTexts(shortcodes, raw.shortcodes);
        collectTexts(shortcodes, raw.shortcode);
        collectTexts(shortcodes, raw.aliases);
        category = firstText(raw.category, raw.group);
    } else {
        return null;
    }
    char = char.replace(/^\s+|\s+$/g, "");
    if (!char || /\s/.test(char)) return null;
    if (!glyphKey(char)) return null;
    return buildEmojiItem(char, joinEmojiField(enName, enKeywords), joinEmojiField(ptName, ptKeywords), shortcodes.join(","), category, true);
}

// options.emojis entries merge over the built-in index by glyph without
// mutating EMOJI_BASE or the caller's list.
function resolveEmojiIndex(customList) {
    if (!customList || !customList.length) return EMOJI_BASE;
    var overrides = Object.create(null);
    var order = [];
    for (var i = 0; i < customList.length; i++) {
        var item = normalizeCustomEmoji(customList[i]);
        if (!item) continue;
        if (!overrides[item.glyphKey]) order.push(item.glyphKey);
        overrides[item.glyphKey] = item;
    }
    if (!order.length) return EMOJI_BASE;
    var out = [];
    for (var b = 0; b < EMOJI_BASE.length; b++) {
        var base = EMOJI_BASE[b];
        if (overrides[base.glyphKey]) {
            out.push(overrides[base.glyphKey]);
            delete overrides[base.glyphKey];
        } else {
            out.push(base);
        }
    }
    for (var o = 0; o < order.length; o++) {
        var key = order[o];
        if (overrides[key]) {
            out.push(overrides[key]);
            delete overrides[key];
        }
    }
    return out;
}

function capitalizeLabel(value) {
    var text = cleanText(value);
    if (!text) return "";
    return text.charAt(0).toUpperCase() + text.slice(1);
}

function emojiDisplayName(item, english) {
    var name = english ? (item.enName || item.ptName) : (item.ptName || item.enName);
    return capitalizeLabel(name) || item.glyph;
}

function emojiSubtitle(item, english) {
    var base = label("emoji", english);
    var category = item.category;
    if (!category) return base;
    var known = EMOJI_CATEGORIES[category];
    if (known) return base + " · " + (english ? known.en : known.pt);
    if (item.isCustom) return base + " · " + truncateText(category, 50);
    return base;
}

function makeEmojiResult(item, english) {
    return {
        id: "emoji:" + emojiIdSuffix(item.glyphKey),
        name: emojiDisplayName(item, english),
        subtitle: emojiSubtitle(item, english),
        symbol: "emoji_emotions",
        kind: "copy",
        text: item.glyph
    };
}

function emojiIdSuffix(key) {
    var out = [];
    for (var i = 0; i < key.length; i++) {
        var code = key.charCodeAt(i);
        if (code >= 0xD800 && code <= 0xDBFF && i + 1 < key.length) {
            var low = key.charCodeAt(i + 1);
            if (low >= 0xDC00 && low <= 0xDFFF) {
                code = (code - 0xD800) * 0x400 + (low - 0xDC00) + 0x10000;
                i++;
            }
        }
        var hex = code.toString(16);
        while (hex.length < 4) hex = "0" + hex;
        out.push(hex);
    }
    return out.join("-");
}

function anyContains(list, needle) {
    for (var i = 0; i < list.length; i++) {
        if (list[i].indexOf(needle) >= 0) return true;
    }
    return false;
}

function anyWordStart(list, needle) {
    for (var i = 0; i < list.length; i++) {
        if (wordStartIndex(list[i], needle) >= 0) return true;
    }
    return false;
}

function maxSubsequence(compacts, needle) {
    var best = 0;
    for (var i = 0; i < compacts.length; i++) {
        var score = subsequenceScore(compacts[i], needle);
        if (score > best) best = score;
    }
    return best;
}

function anyOneEditApart(token, words) {
    if (token.length < 4 || /^[0-9]+$/.test(token)) return false;
    for (var i = 0; i < words.length; i++) {
        if (words[i].length >= 4 && Math.abs(words[i].length - token.length) <= 1 && oneEditApart(token, words[i])) return true;
    }
    return false;
}

// Emoji score scale: exact glyph 2000, exact shortcode 960, exact name 920,
// exact keyword 860, prefixes 640..800, substrings 560..660, all tokens
// 600.., fuzzy 170..340, typo 190. Global search keeps >= 520.
function scoreEmoji(item, qNorm, qCompact, qTokens, rawKey, typedGlyph, fuzzy) {
    if (typedGlyph && item.glyphKey === typedGlyph) return 2000;
    if (!qNorm) return 0;
    var best = 0;
    if (rawKey && item.shortKeys.indexOf(rawKey) >= 0) best = 960;

    var names = item.nameNorms;
    for (var i = 0; i < names.length; i++) {
        var name = names[i];
        if (!name) continue;
        var sName = 0;
        if (name === qNorm) sName = 920;
        else if (name.indexOf(qNorm) === 0) sName = 800 - Math.min(30, name.length - qNorm.length);
        else if (wordStartIndex(name, qNorm) >= 0) sName = 760;
        else if (name.indexOf(qNorm) >= 0) sName = 660;
        else if (qCompact.length >= 2) {
            var nc = item.nameCompacts[i];
            if (nc.indexOf(qCompact) === 0) sName = 700;
            else if (nc.indexOf(qCompact) >= 0) sName = 620;
        }
        if (sName > best) best = sName;
    }

    var kws = item.kwNorms;
    for (var k = 0; k < kws.length; k++) {
        var kw = kws[k];
        if (!kw) continue;
        var sKw = 0;
        if (kw === qNorm) sKw = 860;
        else if (kw.indexOf(qNorm) === 0) sKw = 740 - Math.min(25, kw.length - qNorm.length);
        else if (wordStartIndex(kw, qNorm) >= 0) sKw = 720;
        else if (kw.indexOf(qNorm) >= 0) sKw = 600;
        else if (qCompact.length >= 2) {
            var kc = item.kwCompacts[k];
            if (kc.indexOf(qCompact) === 0) sKw = 640;
            else if (kc.indexOf(qCompact) >= 0) sKw = 560;
        }
        if (sKw > best) best = sKw;
    }

    if (qTokens.length > 1) {
        var every = true;
        var inNamesAll = true;
        var sum = 0;
        for (var t = 0; t < qTokens.length; t++) {
            var tok = qTokens[t];
            var piece = 0;
            if (anyContains(item.nameNorms, tok) || (tok.length >= 3 && anyContains(item.nameCompacts, tok))) {
                piece = anyWordStart(item.nameNorms, tok) ? 1 : 0.82;
            } else if (item.allNormJoined.indexOf(tok) >= 0 || (tok.length >= 3 && anyContains(item.kwCompacts, tok))) {
                piece = 0.75;
                inNamesAll = false;
            } else if (fuzzy && tok.length >= 2) {
                var fq = Math.max(maxSubsequence(item.nameCompacts, tok), maxSubsequence(item.kwCompacts, tok) * 0.85);
                if (fq <= 0) { every = false; break; }
                piece = fq * 0.6;
                inNamesAll = false;
            } else {
                every = false;
                break;
            }
            sum += piece;
        }
        if (every) {
            var avg = sum / qTokens.length;
            var tokenScore = Math.round(420 + avg * 140 + (inNamesAll ? 40 : 0));
            if (tokenScore > best) best = tokenScore;
        }
    }

    if (fuzzy && best < 520) {
        if (qCompact.length >= 2) {
            var fName = maxSubsequence(item.nameCompacts, qCompact);
            if (fName > 0) {
                var sFuzzyName = 200 + Math.round(fName * 140);
                if (sFuzzyName > best) best = sFuzzyName;
            }
            if (best < 340) {
                var fKw = maxSubsequence(item.kwCompacts, qCompact);
                if (fKw > 0) {
                    var sFuzzyKw = 170 + Math.round(fKw * 120);
                    if (sFuzzyKw > best) best = sFuzzyKw;
                }
            }
        }
        if (best === 0) {
            for (var q = 0; q < qTokens.length; q++) {
                if (anyOneEditApart(qTokens[q], item.words)) { best = 190; break; }
            }
        }
    }
    return best;
}

function emojiPrefixedResults(term, opts, limit) {
    var index = resolveEmojiIndex(opts.emojis);
    var q = makeQuery(term);
    var typed = glyphKey(term);
    var key = shortKey(term);
    var hits = [];
    for (var i = 0; i < index.length; i++) {
        var item = index[i];
        var score = scoreEmoji(item, q.norm, q.compact, q.tokens, key, typed, opts.fuzzy);
        if (score > 0) hits.push({ score: score, order: i, item: item });
    }
    hits.sort(function (a, b) {
        if (b.score !== a.score) return b.score - a.score;
        return a.order - b.order;
    });
    var out = [];
    var count = Math.min(hits.length, limit);
    for (var h = 0; h < count; h++) out.push(makeEmojiResult(hits[h].item, opts.english));
    return out;
}

// ":" is shared by actions and emojis: ": term" or a lone ":" lists/searches
// actions; ":term" returns emojis when any match, otherwise actions; a closed
// ":term:" without an emoji match yields nothing.
function colonQuery(raw, opts, limit) {
    var after = raw.slice(1);
    var first = after.charAt(0);
    if (!after || first === " " || first === "\t") {
        if (!opts.commands) return [];
        return actionList(after.replace(/^\s+|\s+$/g, ""), opts, limit);
    }
    var closed = after.length > 1 && after.charAt(after.length - 1) === ":" && !/\s/.test(after);
    var term = closed ? after.slice(0, after.length - 1) : after;
    if (opts.emoji && term) {
        var hits = emojiPrefixedResults(term, opts, limit);
        if (hits.length) return hits;
    }
    if (closed) return [];
    if (!opts.commands) return [];
    return actionList(term, opts, limit);
}

// ---------------------------------------------------------------------------
// Web suggestion (URL only, fixed providers, opt-in)

// encodeURIComponent throws on unpaired UTF-16 surrogates (arbitrary text can
// contain them), so replace lone surrogates with U+FFFD before encoding.
function encodeQueryText(value) {
    var text = rawText(value);
    var safe = "";
    for (var i = 0; i < text.length; i++) {
        var code = text.charCodeAt(i);
        if (code >= 0xD800 && code <= 0xDBFF) {
            var next = i + 1 < text.length ? text.charCodeAt(i + 1) : 0;
            if (next >= 0xDC00 && next <= 0xDFFF) {
                safe += text.charAt(i) + text.charAt(i + 1);
                i++;
            } else {
                safe += "\uFFFD";
            }
        } else if (code >= 0xDC00 && code <= 0xDFFF) {
            safe += "\uFFFD";
        } else {
            safe += text.charAt(i);
        }
    }
    try {
        return encodeURIComponent(safe);
    } catch (error) {
        return encodeURIComponent(safe.replace(/[\uD800-\uDFFF]/g, ""));
    }
}

function makeWebResult(raw, provider, english) {
    var url = provider.prefix + encodeQueryText(raw);
    var shown = truncateText(raw, 60);
    var name = (english ? "Search " + provider.label : "Pesquisar no " + provider.label) + ": \"" + shown + "\"";
    return {
        id: "web:" + provider.id + ":" + raw,
        name: name,
        subtitle: label("searchWeb", english) + " · " + provider.host,
        symbol: "public",
        kind: "web",
        text: url
    };
}
