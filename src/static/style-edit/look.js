/* The Style Edit quiz, wardrobe rules and share-card artwork. */
(() => {
  const words = (en, zh, ja) => ({ en, zh, ja });
  const scene = (label, title, relaxedTitle, reason, layers, shoes, extras) => ({
    label, title, relaxedTitle, reason, groups: [layers, shoes, extras],
  });
  const scenes = {
    work: scene(
      words("Daily commute", "日常通勤", "通勤"), words("Desk to Dinner", "下班也好看", "仕事帰りもサマになるコーデ"), words("The Easy Commute", "轻松去上班", "気軽に着られる通勤コーデ"),
      words("An easy combination for the office and whatever comes after.", "给上班和下班后都能穿的轻松搭配。", "オフィスにも仕事帰りのお出かけにも合わせやすい組み合わせです。"),
      ["C001", "C004", "C013", "C010", "C003"], ["C026", "C025", "C029"], ["C031", "C033", "C038", "C032"],
    ),
    party: scene(
      words("Evening out", "晚间聚会", "夜のお出かけ"), words("After-Dark Edit", "夜色派对", "夜のお出かけコーデ"), words("Off-Duty Party", "轻松赴约", "気取らないパーティーコーデ"),
      words("An evening look with room for one detail that stands out.", "给晚间聚会留一个亮点，其他单品衬托它。", "主役のアイテムを一つ選び、ほかのアイテムは控えめにまとめました。"),
      ["C004", "C008", "C001", "C010"], ["C026", "C025", "C029"], ["C032", "C033", "C031"],
    ),
    cozy: scene(
      words("Slow weekend", "慵懒周末", "のんびり過ごす休日"), words("The Soft Weekend", "柔软周末", "やわらかな休日コーデ"), words("Sunday Reset", "周日放松", "くつろぎの休日コーデ"),
      words("A softer look for taking the day at your own pace.", "适合慢慢过一天的柔软搭配。", "自分のペースで一日を過ごせる、やわらかな着心地の組み合わせです。"),
      ["C003", "C010", "C013", "C009"], ["C027", "C025"], ["C038", "C033", "C031"],
    ),
    travel: scene(
      words("Weekend away", "周末出游", "週末の小旅行"), words("Carry-On Chic", "精致出走", "きちんと見える旅コーデ"), words("The Easy Getaway", "轻装出游", "身軽に楽しむ旅コーデ"),
      words("An easy mix for packing light and getting out the door.", "给一场轻装出游准备的搭配。", "荷物を増やさず、さっと出かけられる組み合わせです。"),
      ["C009", "C003", "C013", "C001"], ["C025", "C029", "C026"], ["C031", "C033", "C038", "C032"],
    ),
  };
  const palettes = {
    neutral: { label: words("Soft neutrals", "柔和中性色", "やわらかなニュートラル"), desc: words("Oatmeal, grey, charcoal", "燕麦色、浅灰、炭黑", "オートミール、グレー、チャコール"), colors: ["#d8c7ad", "#d8d8d3", "#343332"], tags: ["燕麦色", "浅灰", "黑色", "象牙白"] },
    rich: { label: words("Deep tones", "浓郁深色", "深みのある色"), desc: words("Burgundy, forest green, navy", "酒红、墨绿、藏青", "バーガンディ、深緑、ネイビー"), colors: ["#584349", "#365144", "#293348"], tags: ["酒红", "墨绿", "藏青"] },
    pastel: { label: words("Soft pastels", "清淡粉彩", "やさしいパステル"), desc: words("Blush, lavender, mist blue", "浅粉、薰衣草紫、雾蓝", "淡いピンク、ラベンダー、ミストブルー"), colors: ["#ddb7bb", "#bdb4d6", "#94aab8"], tags: ["浅粉", "薰衣草紫", "雾霾蓝"] },
    warm: { label: words("Golden warms", "暖金色调", "温かみのある色"), desc: words("Caramel, mustard, oatmeal", "焦糖、芥末黄、燕麦色", "キャラメル、マスタード、オートミール"), colors: ["#a6653b", "#c49b4d", "#e3cfb2"], tags: ["焦糖", "芥末黄", "燕麦色"] },
  };
  const moods = {
    polished: { label: words("More dressed up", "更精致一点", "きちんとした雰囲気"), desc: words("Clean lines and a sharper finish.", "利落线条，加一点精致感。", "すっきりしたシルエットで、少しドレッシーに。") },
    relaxed: { label: words("Keep it easy", "更轻松一点", "リラックスした雰囲気"), desc: words("Comfy pieces I can move in.", "自然舒服，走动也自在。", "動きやすく、着心地のいいアイテム。") },
  };
  const questions = [
    { key: "occasion", title: words("What are you dressing for?", "今天想穿去哪里？", "どんな場面に着ていきますか？"),
      hint: words("Choose one to get started.", "先选一个场合。", "まずは場面を一つ選んでください。"),
      options: Object.entries(scenes).map(([key, value]) => ({ key, label: value.label, image: value.groups[0][0] })) },
    { key: "palette", title: words("Which colours would you wear?", "你想穿什么色系？", "どんな色を着たいですか？"),
      hint: words("Choose a palette you’d reach for.", "选一组你平时愿意穿出门的颜色。", "普段選びたくなる色を一つ選んでください。"),
      options: Object.entries(palettes).map(([key, value]) => ({ key, ...value })) },
    { key: "mood", title: words("How dressed up do you want to feel?", "你想穿得精致一点，还是轻松一点？", "どんな雰囲気にしたいですか？"),
      hint: words("This helps pick the shoes and finishing touches.", "这一题帮你选鞋和配饰。", "靴や小物を選ぶヒントになります。"),
      options: Object.entries(moods).map(([key, value]) => ({ key, ...value })) },
  ];
  const atlas = "/static/style-edit/wardrobe-atlas.png";
  const art = [
    "C001", "C004", "C003", "C009",
    "C025", "C026", "C027", "C029",
    "C031", "C032", "C033", "C037",
    "C008", "C010", "C013", "C038",
  ];
  const relaxedItems = new Set(["C003", "C009", "C025", "C027", "C029", "C031", "C038"]);
  const roles = [words("Main piece", "搭配主件", "主役のアイテム"), words("Shoes", "鞋履", "靴"), words("Accessory", "配饰", "小物")];
  const itemNotes = {
    C001: words("Soft florals pair well with simple shoes.", "柔和碎花，搭简单的鞋就能出门。", "やわらかな花柄にはシンプルな靴が合います。"),
    C003: words("A soft knit to layer over a tee.", "可以套在基础款 T 恤外面。", "Tシャツの上に重ねやすい、やわらかなニットです。"),
    C004: words("Satin gives the look a dressier finish.", "缎面光泽让整套搭配更精致。", "サテンの光沢が全体を上品に見せます。"),
    C008: words("Quieter pieces let the sequins stand out.", "用低调的鞋和配饰衬托亮片。", "靴と小物を控えめにすると、スパンコールが引き立ちます。"),
    C009: words("Matching linen separates are easy to pack together.", "亚麻上下装已经配好，出游打包更省心。", "上下がそろったリネンは荷づくりが楽です。"),
    C010: words("Layer it over a simple base on cooler days.", "天气凉时，叠在简单的打底外面。", "肌寒い日はシンプルなインナーの上に羽織れます。"),
    C013: words("The crisp collar keeps the look tidy.", "利落的领口让日常穿搭更有精神。", "すっきりした襟元で清潔感が出ます。"),
    C025: words("Trainers for a day with more walking.", "走路多的时候可以选休闲运动鞋。", "たくさん歩く日に向いたスニーカーです。"),
    C026: words("A low heel for a dressier finish.", "小低跟让整套更精致。", "ローヒールできちんとした印象に仕上がります。"),
    C027: words("Soft slip-ons for a day indoors.", "适合待在室内的柔软拖鞋。", "家で過ごす日にぴったりのやわらかな履き心地です。"),
    C029: words("An easy, woven flat for warmer days.", "天气暖时可以穿这双编织平底鞋。", "暖かい日に履きやすい編み地のフラットサンダルです。"),
    C031: words("Room for the things you carry daily.", "能带齐一天要用的东西。", "一日分の持ち物が入るゆったりサイズです。"),
    C032: words("A warm accent, with a little shine.", "暖色和链条给整套添一点亮点。", "暖色とチェーンがコーデのアクセントになります。"),
    C033: words("Tie it at the neck or onto a bag.", "可系在颈间或包上。", "首元にもバッグにも結べます。"),
    C038: words("A knit accent for cooler days.", "天凉时加一顶针织帽。", "肌寒い日にニットのアクセントを加えます。"),
  };
  const itemNamesJa = {
    C001: "オートミールの小花柄ミディワンピース",
    C003: "オートミールのニットカーディガン",
    C004: "深緑のサテンシャツ",
    C008: "キャラメル色のスパンコールトップス",
    C009: "ネイビーのリネンセットアップ",
    C010: "淡いピンクのウール混ロングコート",
    C013: "くすみブルーのオックスフォードシャツ",
    C025: "ライトグレーの厚底スニーカー",
    C026: "オートミールのポインテッドトゥ・ローヒールパンプス",
    C027: "淡いピンクのふわふわルームシューズ",
    C029: "ラベンダーの編み込みフラットサンダル",
    C031: "バーガンディの大きめトートバッグ",
    C032: "マスタード色のチェーンショルダーバッグ",
    C033: "深緑のサテンスクエアスカーフ",
    C038: "ライトグレーのリブニット帽",
  };
  const sprite = (id) => {
    const index = art.indexOf(id);
    return index < 0 ? null : { col: index % 4, row: Math.floor(index / 4) };
  };
  const spriteStyle = (id) => {
    const position = sprite(id);
    return position ? `--x:${position.col / 3 * 100}%;--y:${position.row / 3 * 100}%` : "";
  };
  function itemName(item, loc) {
    if (loc === "ja") return itemNamesJa[item.item_id] || item.name_en;
    return loc === "zh" ? item.name_zh : item.name_en;
  }

  function makeLook(answers, wardrobe) {
    const { occasion, palette, mood } = answers;
    const scene = scenes[occasion];
    const colors = palettes[palette];
    if (!scene || !colors || !moods[mood]) return null;

    const groups = scene.groups.map((ids, slot) => ids.map((id, position) => {
      const item = wardrobe.get(id);
      if (!item) return null;
      const paletteMatch = colors.tags.includes(item.color);
      const moodMatch = relaxedItems.has(id) === (mood === "relaxed");
      const moodWeight = slot === 0 ? 2 : 5.5;
      return { item, score: (paletteMatch ? 5 : 0) + (moodMatch ? moodWeight : 0) - position / 2 };
    }).filter(Boolean).sort((a, b) => b.score - a.score).map(({ item }) => item));
    if (groups.some((group) => group.length === 0)) return null;

    return {
      title: mood === "relaxed" ? scene.relaxedTitle : scene.title,
      reason: scene.reason,
      answers: { ...answers },
      groups,
      indices: groups.map(() => 0),
      seen: [],
    };
  }

  function describeItem(look, item, loc) {
    const note = itemNotes[item.item_id]?.[loc];
    if (!note) return "";
    if (!palettes[look.answers.palette].tags.includes(item.color)) return note;
    const lead = { en: "Matches your colours. ", zh: "符合你选的色系。", ja: "選んだ色に合います。" };
    return lead[loc] + note;
  }

  function selectedItems(look, indices = look.indices) {
    return look.groups.map((group, slot) => group[indices[slot]]);
  }

  function priceCents(item) {
    return Math.round(item.price_usd * 100);
  }

  function totalCents(look, indices = look.indices) {
    return selectedItems(look, indices).reduce((total, item) => total + priceCents(item), 0);
  }

  function combinations(look) {
    const [main, shoes, accessories] = look.groups;
    return main.flatMap((_, a) => shoes.flatMap((_, b) => accessories.map((_, c) => {
      const indices = [a, b, c];
      return {
        indices, total: totalCents(look, indices), rank: a + b + c,
        key: selectedItems(look, indices).map((item) => item.item_id).join("/"),
        changes: indices.filter((index, slot) => index !== look.indices[slot]).length,
      };
    })));
  }

  function budgetLooks(look, limit, order) {
    const all = combinations(look);
    const totals = all.map((entry) => entry.total);
    const direction = order === "low" ? 1 : -1;
    const options = all.filter((entry) => entry.total <= limit)
      .sort((a, b) => direction * (a.total - b.total) || a.rank - b.rank);
    return { options, lowest: Math.min(...totals), highest: Math.max(...totals) };
  }

  function nextLook(look, limit = Infinity) {
    const alternatives = combinations(look).filter((entry) => entry.changes && entry.total <= limit)
      .sort((a, b) => a.rank - b.rank);
    if (!alternatives.length) return null;
    const current = selectedItems(look).map((item) => item.item_id).join("/");
    let seen = [...new Set([...look.seen, current])];
    let fresh = alternatives.filter((entry) => !seen.includes(entry.key));
    if (!fresh.length) {
      seen = [current];
      fresh = alternatives;
    }
    look.seen = seen;
    return (fresh.find((entry) => entry.changes >= 2) || fresh[0]).indices;
  }

  let loadedAtlas;
  function loadAtlas() {
    loadedAtlas ||= new Promise((resolve, reject) => {
      const image = new Image();
      image.onload = () => resolve(image);
      image.onerror = () => reject(new Error("Wardrobe artwork unavailable"));
      image.src = atlas;
    }).catch((error) => {
      loadedAtlas = null;
      throw error;
    });
    return loadedAtlas;
  }

  function wrap(ctx, text, maxWidth) {
    const lines = [];
    const pieces = /\s/.test(text) ? text.split(/(\s+)/) : [...text];
    let line = "";
    for (const piece of pieces) {
      if (line && ctx.measureText(line + piece).width > maxWidth) {
        lines.push(line.trim());
        line = piece.trimStart();
      } else {
        line += piece;
      }
    }
    if (line) lines.push(line.trim());
    return lines;
  }

  async function cardFile(look, loc) {
    const items = selectedItems(look);
    const source = await loadAtlas();
    const canvas = document.createElement("canvas");
    canvas.width = 960;
    canvas.height = 780;
    const ctx = canvas.getContext("2d");
    const tileW = source.naturalWidth / 4;
    const tileH = source.naturalHeight / 4;

    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = "#171717";
    ctx.fillRect(0, 0, canvas.width, 310);
    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 23px Arial, sans-serif";
    const cardLabel = { en: "THE STYLE EDIT", zh: "我的风格卡", ja: "わたしのコーデカード" };
    ctx.fillText(cardLabel[loc], 54, 60);
    ctx.font = "bold 52px Arial, sans-serif";
    ctx.fillText(look.title[loc], 54, 134);
    ctx.font = "24px Arial, sans-serif";
    wrap(ctx, look.reason[loc], 844).forEach((line, index) => ctx.fillText(line, 54, 184 + index * 35));

    items.forEach((item, index) => {
      const x = 54 + 288 * index;
      const position = sprite(item.item_id);
      ctx.drawImage(source, position.col * tileW, position.row * tileH, tileW, tileH, x, 342, 272, 272);
      ctx.fillStyle = "#565656";
      ctx.font = "21px Arial, sans-serif";
      ctx.fillText(roles[index][loc], x, 650);
      ctx.fillStyle = "#171717";
      ctx.font = "bold 23px Arial, sans-serif";
      wrap(ctx, itemName(item, loc), 262).forEach((line, lineIndex) => ctx.fillText(line, x, 683 + lineIndex * 29));
    });

    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
    if (!blob) throw new Error("Unable to export look card");
    return new File([blob], "the-style-edit.png", { type: "image/png" });
  }

  window.StyleEdit = {
    questions, roles, spriteStyle, itemName, makeLook, selectedItems, describeItem, cardFile,
    priceCents, totalCents, budgetLooks, nextLook,
  };
})();
