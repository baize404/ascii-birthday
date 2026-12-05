# ascii-birthday 🏐

A volleyball-themed birthday page drawn with coloured ASCII characters. A rally plays out, the last spike flies at the screen and shatters, and the pieces fly together into a portrait of the birthday person. Then you spike the candles out.

**Live:** https://baize404.github.io/ascii-birthday/

用彩色 ASCII 字元做的排球慶生網頁。先打一段排球，比分一路衝到 21；最後一球扣殺朝螢幕飛來、炸開，碎片飛回來拼成壽星的樣子。接著打出 HAPPY BIRTHDAY 和名字，最後點畫面把蠟燭一根一根「扣殺」熄掉。

<img src="preview.png" width="600" alt="ASCII birthday preview">

▶ [preview.mp4](preview.mp4)（37 秒，直式，預覽影片沒有聲音）

## 怎麼玩 / How it plays

1. 打開網址，點一下「接球」（這一下也會打開聲音）
2. 看一段排球：發球、救球、殺球得分，比分跑到 21
3. MATCH POINT，最後一球扣向鏡頭、炸開，字元聚成壽星
4. HAPPY BIRTHDAY、名字、蛋糕依序出現
5. 許個願，點畫面：每點一下就有一顆球飛去打熄一根蠟燭
6. 全部熄掉後放彩帶、播生日快樂歌，打出祝福

手機、電腦都能看，直式和橫式會自動換版面。右上角可以開關聲音，結束後左上角可以再看一次。

## 改名字和祝福 / Customize

改 `index.html` 最上面的 `CONFIG`：

```js
const CONFIG = {
  name: 'Hooty',
  age: 21,              // 0 = 不顯示年紀，比分打到 25
  message: '生日快樂！...',
  from: '',             // 例如 'from Ryan'
  teamA: '壽星',
  teamB: '煩惱',
};
```

不改程式也可以，用網址參數覆蓋：

```
https://baize404.github.io/ascii-birthday/?name=Hooty&age=21&msg=生日快樂&from=Ryan
```

年紀 1–9 歲時蠟燭根數等於年紀，其他時候是 5 根，年紀寫在蛋糕上。

## 換成別人的照片 / Use another photo

人像是用 `tools/make_portrait.py` 從照片轉出來的。轉完只留下字元和顏色（`portrait.js`），**原始照片不會進 repo**（`.gitignore` 也擋掉了 jpg/png 照片）。

```bash
pip install numpy pillow opencv-python
pip install rembg onnxruntime        # 自動去背（第一次會下載模型）

python tools/make_portrait.py photo.jpg --preview check.png
python tools/make_portrait.py photo.jpg --crop 110,20,590,460   # 裁成頭和肩膀
```

- `--crop x0,y0,x1,y1`：照片裡要用的範圍（像素），留頭和肩膀效果最好
- `--mask mask.png`：自己準備的去背遮罩（白色 = 人）
- `--edges 0.2`：多少比例的格子畫成 `- / | \` 線條，數字越大輪廓越明顯
- 會輸出 48、64、84、108 欄四種大小，網頁會挑最適合螢幕的那一個

## 本機執行 / Run locally

```bash
python3 -m http.server 8000
# 打開 http://localhost:8000
```

測試用參數：`?at=12` 直接跳到第 12 秒、`?mute` 靜音、`?auto` 不用點就開始。

## 原理 / How it works

- 整個畫面是一張 canvas，上面每個字元各自畫在格子上，所以東西可以平滑移動，不會一格一格跳
- 排球是一顆真的 3D 球：每個格子算出球面的法向量，轉到球自己的座標，判斷落在 18 片皮裡的哪一片（黃、藍、白），再用光照亮度挑字元 ` .:-=+*#%@`
- 爆炸後每個粒子都對應人像的一格，它的起點、炸開的方向、出發時間都是固定的，所以動畫是時間的函數，`?at=` 可以直接跳到任何一刻
- HAPPY BIRTHDAY 和名字是先用粗體字畫在看不見的 canvas 上，再按每格的覆蓋率換成 `# * + .`，中文名字也可以
- 聲音全部用 Web Audio 即時合成：哨音、擊球、落地、爆炸、音樂盒版生日快樂歌，沒有音檔

## 檔案 / Files

| 檔案 | 用途 |
| --- | --- |
| `index.html` | 整個網頁（畫面、動畫、聲音、互動） |
| `portrait.js` | 人像的字元和顏色（由工具產生） |
| `tools/make_portrait.py` | 照片 → ASCII 人像 |
| `preview.png` / `preview.mp4` | 預覽圖和預覽影片 |
