# QR Code Generator Prototype

## System Requirements

Build a dynamic QR code system where:
- Users submit a long URL and get back a short URL token + QR code image
- The QR code encodes a short URL that redirects (302) to the original URL via your server
- Users can modify the target URL after QR code creation
- Users can delete a QR code (soft delete)
- Users can optionally set an expiration timestamp on create or update
- Deleted or expired links return appropriate HTTP status codes
- URL validation: format check, normalization, malicious URL blocking

## Design Questions

Answer these before you start coding:

1. **Static vs Dynamic QR Code:** Why does this system use dynamic QR codes (encode short URL) instead of static (encode original URL directly)? When would you choose static instead?

2. **Token Generation:** How will you generate short URL tokens? What happens when two different URLs produce the same token? How does collision probability change as the number of tokens grows?

3. **Redirect Strategy:** Why 302 (temporary) instead of 301 (permanent)? What are the trade-offs for analytics, URL modification, and latency?

4. **URL Normalization:** What normalization rules do you need? Why is `http://Example.com/` and `https://example.com` potentially the same URL?

5. **Error Semantics:** What should happen when someone scans a deleted link vs a non-existent link? Should the HTTP status codes be different?

## Design Answer
1. Dynamic QR Code 代表 QR Code 存的不是原始長網址, 而是我們 Server 控制的短網址 e.g. Https://yourWeb.com/{token}
   當使用者掃描 QR Code 時，請求會先進入我們的 Server，再由 Server 根據 token 查詢目前對應的目標 URL 並 redirect
   這樣帶來的好處有
   1. 能做 request 資料分析 e.g. 紀錄掃描次數
   2. 能控制產生的 QR code 例如:
      - 能修改已產生 QR Code 對應的目標 URL
      - 能刪除已產生 QR Code 對應的目標 URL
   3. 能阻擋惡意網址 e.g.  若目標 URL 為惡意網址, 能拒絕 redirect
   
   Static QR Code 代表 QR code 產生後, 目標 URL 就不能再修改了. 想換 URL, 只能重新產生新的 QR code
   我僅會在以下情境考慮 Static QR code
      - 目標 URL 永遠不用改
      - 不需要 request 資料分析
      - 沒辦法接受 server 有 downtime 的風險
      - 若 QR Code 內容本身是離線可讀的資料，例如 Wi-Fi 設定、純文字展品說明，或不希望依賴我們的 redirect server，就適合 Static QR Code。

2. 使用安全隨機數產生 Base62 token。
   Base62 使用字元 [0-9A-Za-z]。如果 token 長度為 7，token space 為 62^7，約 3.5 兆種可能組合。
   建立 QR Code 時，系統會產生一組 token，並嘗試寫入資料庫。資料庫的 token 欄位必須加上 unique constraint，作為唯一性的最終保證。如果 insert 時發生 unique violation，代表 token collision，系統會重新產生 token 並 retry。

   collision 機率會隨著已產生 token 數量增加而上升，近似符合 birthday paradox：probability ≈ n² / 2N

   其中 n 是已產生 token 數量，N 是 token space。也就是說，token 數量越多，碰撞機率大約跟 n² 成長。

   我認為 7 碼對 prototype 可以接受，但如果日後產品規模變大，會考慮增加到 8～10 碼，並保留 retry 機制。

   教材使用 SHA-256 的原因，是為了把 URL 加 nonce 後打散成固定長度且分布均勻的 hash，再轉成 Base62 token。如果只使用 SHA-256(normalized_url)，同一個長網址會永遠得到同一個短碼；若希望同一 URL 也能建立多個不同 QR Code，就需要加入 nonce 或 secret。

3. 因為這個需求 "Users can modify the target URL after QR code creation"
   若採用 301 Moved Permanently, client 可能會 cache 第一次 redirect 的結果. 這導致即使後續更新目標 URL, client 仍可能被 redirect 舊的 URL.
   使用 302 Found 的好處是
   - 支援修改目標 URL
   - 每次使用者掃描 Qr Code 都會先到 Server , 故可以進行 request 資料分析
   - 不容易被 client 永久快取到舊的 URL
   - 可以處理 delete/expired 狀態  
   使用 302 Found 的壞處是
   - 每次使用者掃描都要經過 Server
   - latency 比較高
   - Server 掛掉時, redirect 也會失效
4. 我會做以下規則
    1. trim 前後空白
    2. 只允許 http 或 https
    3. 必須有合法 hostname
    4. scheme 轉小寫
    5. hostname 轉小寫
    6. 移除 default port
    7. 若 path 為空，統一補成 `/`；但不強制修改非空 path 的結尾 `/`，避免改變 URL 語意。
    8. 保留 path 大小寫
    9. 保留 query string
    10. 保留 fragment
    11. 阻擋危險 scheme
    12. 阻擋惡意 domain 和 subdomain
    13. 阻擋 localhost、private IP、loopback、link-local IP
   
   `http://Example.com/` and `https://example.com` 嚴格說起來並非相同的URL ,只是
   實務上很多網站對待他們的方式是一樣的. 另外 hostName對於大小寫是不敏感的.

5. "如果 token 存在，但已經被刪除" 以及 "如果 token 存在，但已經過期"
   皆回傳 410 Gone(這個資源以前存在，但現在已經不可用).
   GET /r/{active_token}      → 302 Found
   GET /r/{deleted_token}     → 410 Gone
   GET /r/{expired_token}     → 410 Gone
   GET /r/{nonexistent_token} → 404 Not Found
   為了避免外面惡意攻擊者猜測哪些Token存在,可考慮讓 deleted / expired 都回傳 404.
   但這是個作業,不需要特別防範 , 所以採用 410

## Verification

Your prototype should pass all of these:
```bash
# Create a QR code
curl -X POST http://localhost:8000/api/qr/create \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com"}'
# → 200, returns {"token": "...", "short_url": "...", "qr_code_url": "...", "original_url": "..."}

# Redirect
curl -o /dev/null -w "%{http_code}" http://localhost:8000/r/{token}
# → 302

# Get info
curl http://localhost:8000/api/qr/{token}
# → 200, returns token metadata

# Update target URL
curl -X PATCH http://localhost:8000/api/qr/{token} \
  -H "Content-Type: application/json" \
  -d '{"url": "https://new-url.com"}'
# → 200

# Redirect now goes to new URL
curl -o /dev/null -w "%{redirect_url}" http://localhost:8000/r/{token}
# → https://new-url.com

# Delete
curl -X DELETE http://localhost:8000/api/qr/{token}
# → 200

# Redirect after delete
curl -o /dev/null -w "%{http_code}" http://localhost:8000/r/{token}
# → 410

# Non-existent token
curl -o /dev/null -w "%{http_code}" http://localhost:8000/r/INVALID
# → 404

# QR code image
# (create a new one first, then)
curl -o /dev/null -w "%{http_code} %{content_type}" http://localhost:8000/api/qr/{token}/image
# → 200 image/png

# Analytics
curl http://localhost:8000/api/qr/{token}/analytics
# → 200, returns {"token": "...", "total_scans": N, "scans_by_day": [...]}
```

## Suggested Tech Stack

Python + FastAPI recommended, but you may use any language/framework.
