-- Lua скрипт для получения всех активных сессий из Redis
-- Возвращает список сессий с ключами и данными пользователей

local session_pattern = 'django.contrib.sessions.cache:*'
local session_keys = redis.call('KEYS', session_pattern)
local sessions = {}

for i, key in ipairs(session_keys) do
    local session_data = redis.call('GET', key)
    if session_data then
        -- Извлекаем данные сессии
        -- Формат ключа: django.contrib.sessions.cache:<session_key>
        local session_key = string.match(key, 'django.contrib.sessions.cache:(.+)')
        if session_key then
            table.insert(sessions, {
                session_key = session_key,
                data = session_data
            })
        end
    end
end

return sessions

