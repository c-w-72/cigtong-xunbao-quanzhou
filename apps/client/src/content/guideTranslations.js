/** v1.8 多语种导览：核心 6 个世遗点位的英文导览 + 闽南语文化词卡（罗马字仅作读音提示）。 */

const GUIDE_TRANSLATIONS = {
  洛阳桥: {
    en: {
      name: 'Luoyang Bridge',
      summary: 'China’s earliest surviving cross-sea beam bridge, first built in the Northern Song dynasty.',
      description: 'Luoyang Bridge spans the mouth of the Luoyang River in Quanzhou. Its oyster-shell foundation and boat-shaped piers are milestones in ancient Chinese bridge engineering.',
      guides: [
        { title: 'Building the bridge', content: 'Luoyang Bridge was first built in the Northern Song dynasty. It is often called one of China’s earliest surviving cross-sea beam bridges. Walk along the stone deck and notice how the heavy slabs rest on the piers.' },
        { title: 'Oyster-shell foundation', content: 'Builders spread oysters around the bridge base. The shells grew together and bound the stones, a technique called “growing oysters to strengthen the foundation”. Look down near the water for traces of this clever idea.' }
      ]
    },
    nan: [
      { roman: 'Lí-hó, hoan-gêng lâi Lo̍h-iông-kiô!', zh: '你好，欢迎来到洛阳桥！' },
      { roman: 'Chit-ê kiô chin kó͘-chá.', zh: '这座桥很有历史。' },
      { roman: 'Lí khoàⁿ, chio̍h-pán hō͘ ô-á chi̍t-ê.', zh: '你看，石板被牡蛎粘在一起。' }
    ]
  },
  开元寺: {
    en: {
      name: 'Kaiyuan Temple',
      summary: 'Quanzhou’s best-known Buddhist temple, famous for its twin stone pagodas and lively religious life.',
      description: 'Kaiyuan Temple in the old city of Quanzhou was first founded in the Tang dynasty. The Zhenguo Pagoda and Renshou Pagoda stand as landmarks of the city.',
      guides: [
        { title: 'The twin pagodas', content: 'Kaiyuan Temple is famous for its twin stone pagodas. The Zhenguo Pagoda and Renshou Pagoda are among the tallest stone pagodas in China. Find the small details carved on their walls.' },
        { title: 'A living temple', content: 'This is not only a museum: people still come here to pray and walk in the gardens. Watch quietly and respect worshippers while you explore.' }
      ]
    },
    nan: [
      { roman: 'Chit sī Khai-goân-sī.', zh: '这是开元寺。' },
      { roman: 'Siang-ê chio̍h-thah chin hó-khoàⁿ!', zh: '两座石塔很好看！' },
      { roman: 'Sì-hū ê ke-lō͘ mā chin ū ì-sù.', zh: '西街的街道也很有意思。' }
    ]
  },
  清净寺: {
    en: {
      name: 'Qingjing Mosque',
      summary: 'One of China’s oldest surviving Islamic mosques, a stone witness to Quanzhou’s maritime trade.',
      description: 'Qingjing Mosque was established in the Northern Song dynasty by Arab traders. Its stone gate and walls show the long history of cross-cultural exchange in Quanzhou.',
      guides: [
        { title: 'A gateway from the sea', content: 'Qingjing Mosque was built by Muslim traders who came to Quanzhou by sea. Look at the stone gate: its pointed arch and carvings show the meeting of cultures.' },
        { title: 'Stone memories', content: 'The surviving stone walls stand beside today’s busy street. Reading the Arabic inscriptions on the gate is a reminder of the many languages once heard in the port.' }
      ]
    },
    nan: [
      { roman: 'Chit sī Chheng-chēng-sī.', zh: '这是清净寺。' },
      { roman: 'Chit-ê chio̍h-kak-chhùi chin ū kó͘-chá ê khì-bī.', zh: '这座石门很有古早味。' },
      { roman: 'Lán ū-ê-lâng saⁿ-chiⁿ sī hó-sū.', zh: '我们彼此尊重是好事。' }
    ]
  },
  天后宫: {
    en: {
      name: 'Tianhou Palace',
      summary: 'Quanzhou’s historic temple dedicated to Mazu, the sea goddess worshipped by sailors and traders.',
      description: 'Tianhou Palace near the old city gate was a spiritual anchor for fishermen and seafarers. Its colorful roof decorations tell many folk stories.',
      guides: [
        { title: 'Protector of the sea', content: 'Tianhou Palace is dedicated to Mazu, a goddess believed to protect sailors. People came here to pray for safe voyages before leaving Quanzhou by sea.' },
        { title: 'Roof stories', content: 'Raise your eyes to the roof. Colorful ceramic figures and carvings show legends, opera scenes and auspicious animals. Pick one figure and guess its story.' }
      ]
    },
    nan: [
      { roman: 'Chit sī Thian-hiō-keng.', zh: '这是天后宫。' },
      { roman: 'Má-chó͘ sī hái-siong ê pó-hō͘-sîn.', zh: '妈祖是海上的保护神。' },
      { roman: 'Hái-siong lâng tshiùⁿ bô͘ khì-hù, chiú-sī sī-sū.', zh: '讨海人出海前会来祈求出海平安。' }
    ]
  },
  六胜塔: {
    en: {
      name: 'Liusheng Pagoda',
      summary: 'A Yuan-dynasty stone pagoda that once served as a landmark for ships entering the harbor.',
      description: 'Liusheng Pagoda is also called the Riguang Pagoda. It has five stories and sits in Shishi, Quanzhou, once serving as a marker for the nearby port.',
      guides: [
        { title: 'A beacon for ships', content: 'Liusheng Pagoda is also known as Riguang Pagoda. For centuries it stood as a landmark beside the harbor, helping sailors recognize the coast.' },
        { title: 'Five stories of stone', content: 'Count the five levels and look for carvings at the base. The octagonal tower is built of stone and shows the importance of the port in the Yuan dynasty.' }
      ]
    },
    nan: [
      { roman: 'Chit sī Lio̍k-sèng-thah.', zh: '这是六胜塔。' },
      { roman: 'Chit-ê thah tī hái-chùi-piⁿ, hō͘ chûn-chí thang khoàⁿ-chhoē.', zh: '这座塔在海边，让船只可以看得到。' },
      { roman: 'Thah ū gō͘ têng, lán lâi sǹg-khí-lâi.', zh: '塔有五层，我们来数一数。' }
    ]
  },
  九日山祈风石刻: {
    en: {
      name: 'Jiuri Mountain Wind-Praying Inscriptions',
      summary: 'Song-dynasty stone inscriptions recording ceremonies for favourable sailing winds.',
      description: 'The inscriptions on Jiuri Mountain were carved by officials who prayed for fair winds for merchant ships. They are valuable evidence of Quanzhou’s maritime trade.',
      guides: [
        { title: 'Praying for wind', content: 'Song officials came to Jiuri Mountain to pray for favourable winds for trading ships. The surviving stone inscriptions record these ceremonies and the dates they were held.' },
        { title: 'Reading the mountain', content: 'Look closely at the inscriptions on the rock. Each line is a message in stone, showing how the whole city depended on the sea and its changing winds.' }
      ]
    },
    nan: [
      { roman: 'Chit sī Kiú-ji̍t-soaⁿ.', zh: '这是九日山。' },
      { roman: 'Chio̍h-pi téng-á ū chin-chē kó͘-chá ê bûn-jī.', zh: '石壁上有许多古早的文字。' },
      { roman: 'Hái-hoong sūn-lī, chûn-chiah tō ē-tàng chhut-hái.', zh: '海风顺利，船只就可以出海。' }
    ]
  }
}

export function getGuideTranslation(name) {
  return GUIDE_TRANSLATIONS[name] || null
}

export const GUIDE_LANGS = [
  { key: 'zh', label: '中文' },
  { key: 'en', label: 'English' },
  { key: 'nan', label: '闽南语' }
]
