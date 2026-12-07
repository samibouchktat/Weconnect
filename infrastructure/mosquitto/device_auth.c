#include <curl/curl.h>
#include <mosquitto.h>
#include <mosquitto_broker.h>
#include <mosquitto_plugin.h>
#include <openssl/crypto.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *device_topic = "weconnect/devices/";
static const char *gateway = "weconnect-gateway";
static const char *health_user = "weconnect-dev";
static const char *health_topic = "weconnect/health/check";

struct auth_config {
    mosquitto_plugin_id_t *id;
    struct curl_slist *headers;
    CURL *http;
    const char *health_password;
    const char *gateway_password;
};

static bool safe_token(const char *s, size_t low, size_t high)
{
    if (s == NULL) return false;
    size_t size = strlen(s);
    return size >= low && size <= high &&
        strspn(s, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-") == size;
}

static bool password_matches(const char *given, const char *expected)
{
    return given && strlen(given) == strlen(expected) &&
        CRYPTO_memcmp(given, expected, strlen(expected)) == 0;
}

static size_t discard_response(char *data, size_t size, size_t count, void *userdata)
{
    (void)data;
    (void)userdata;
    return size * count;
}

static bool post(struct auth_config *config, const char *url, const char *body)
{
    CURL *http = config->http;
    long status = 0;
    curl_easy_setopt(http, CURLOPT_URL, url);
    curl_easy_setopt(http, CURLOPT_POSTFIELDS, body);
    CURLcode result = curl_easy_perform(http);
    curl_easy_setopt(http, CURLOPT_POSTFIELDS, NULL);
    return result == CURLE_OK &&
        curl_easy_getinfo(http, CURLINFO_RESPONSE_CODE, &status) == CURLE_OK &&
        (status == 200 || status == 204);
}

static int check_password(int event, void *event_data, void *userdata)
{
    (void)event;
    struct mosquitto_evt_basic_auth *request = event_data;
    struct auth_config *config = userdata;
    const char *username = request->username;
    const char *client_id = mosquitto_client_id(request->client);
    if (username == NULL || client_id == NULL) return MOSQ_ERR_AUTH;
    if (strcmp(username, gateway) == 0)
        return strcmp(client_id, gateway) == 0 &&
            password_matches(request->password, config->gateway_password)
            ? MOSQ_ERR_SUCCESS : MOSQ_ERR_AUTH;
    if (strcmp(username, health_user) == 0)
        return strcmp(client_id, gateway) != 0 && strncmp(client_id, "dev_", 4) != 0 &&
            password_matches(request->password, config->health_password)
            ? MOSQ_ERR_SUCCESS : MOSQ_ERR_AUTH;

    if (!safe_token(username, 28, 28) || strncmp(username, "dev_", 4) != 0 ||
        strcmp(client_id, username) != 0 || !safe_token(request->password, 43, 43))
        return MOSQ_ERR_AUTH;

    char body[160];
    snprintf(body, sizeof(body),
        "{\"identifier\":\"%s\",\"secret\":\"%s\",\"protocol_id\":\"mqtt\"}",
        username, request->password);
    bool allowed = post(config, "http://core-api:8000/internal/v1/device-access/verify", body);
    OPENSSL_cleanse(body, sizeof(body));
    return allowed ? MOSQ_ERR_SUCCESS : MOSQ_ERR_AUTH;
}

static bool device_channel(const char *topic, const char *suffix)
{
    size_t prefix = strlen(device_topic);
    if (strncmp(topic, device_topic, prefix) != 0 ||
        strlen(topic) != prefix + 36 + strlen(suffix)) return false;
    const char *id = topic + prefix;
    if (strcmp(id + 36, suffix) != 0) return false;
    for (size_t i = 0; i < 36; i++) {
        bool separator = i == 8 || i == 13 || i == 18 || i == 23;
        if (separator ? id[i] != '-' : strchr("0123456789abcdef", id[i]) == NULL) return false;
    }
    return true;
}

static int check_topic(int event, void *event_data, void *userdata)
{
    (void)event;
    struct mosquitto_evt_acl_check *request = event_data;
    const char *topic = request->topic;
    const char *username = mosquitto_client_username(request->client);
    if (username == NULL || topic == NULL) return MOSQ_ERR_ACL_DENIED;
    if (strcmp(username, health_user) == 0)
        return request->access == MOSQ_ACL_WRITE && strcmp(topic, health_topic) == 0
            ? MOSQ_ERR_SUCCESS : MOSQ_ERR_ACL_DENIED;
    bool ingress = device_channel(topic, "/telemetry") || device_channel(topic, "/ack");
    bool commands = device_channel(topic, "/commands");
    if (strcmp(username, gateway) == 0) {
        if (request->access == MOSQ_ACL_SUBSCRIBE &&
            (strcmp(topic, "weconnect/devices/+/telemetry") == 0 ||
             strcmp(topic, "weconnect/devices/+/ack") == 0)) return MOSQ_ERR_SUCCESS;
        if (request->access == MOSQ_ACL_READ && ingress) return MOSQ_ERR_SUCCESS;
        return request->access == MOSQ_ACL_WRITE && commands && !request->retain
            ? MOSQ_ERR_SUCCESS : MOSQ_ERR_ACL_DENIED;
    }
    bool allowed = (request->access == MOSQ_ACL_WRITE && ingress && !request->retain) ||
        ((request->access == MOSQ_ACL_SUBSCRIBE || request->access == MOSQ_ACL_READ) && commands);
    if (!allowed || !safe_token(username, 28, 28) || strncmp(username, "dev_", 4) != 0)
        return MOSQ_ERR_ACL_DENIED;

    char body[150];
    snprintf(body, sizeof(body),
        "{\"identifier\":\"%s\",\"device_id\":\"%.36s\",\"protocol_id\":\"mqtt\"}",
        username, topic + strlen(device_topic));
    return post(userdata, "http://core-api:8000/internal/v1/device-access/authorize", body)
        ? MOSQ_ERR_SUCCESS : MOSQ_ERR_ACL_DENIED;
}

int mosquitto_plugin_version(int count, const int *versions)
{
    for (int i = 0; i < count; i++)
        if (versions[i] == 5) return 5;
    return -1;
}

int mosquitto_plugin_cleanup(void *userdata, struct mosquitto_opt *options, int count)
{
    (void)options;
    (void)count;
    struct auth_config *config = userdata;
    if (!config) return MOSQ_ERR_SUCCESS;
    mosquitto_callback_unregister(config->id, MOSQ_EVT_BASIC_AUTH, check_password, NULL);
    mosquitto_callback_unregister(config->id, MOSQ_EVT_ACL_CHECK, check_topic, NULL);
    if (config->http) curl_easy_cleanup(config->http);
    curl_slist_free_all(config->headers);
    curl_global_cleanup();
    free(config);
    return MOSQ_ERR_SUCCESS;
}

int mosquitto_plugin_init(
    mosquitto_plugin_id_t *id, void **userdata, struct mosquitto_opt *options, int count
)
{
    (void)options;
    (void)count;
    const char *token = getenv("SERVICE_TOKEN");
    const char *health = getenv("MOSQUITTO_PASSWORD");
    const char *gateway_secret = getenv("MQTT_GATEWAY_PASSWORD");
    if (!safe_token(token, 32, 128) || !safe_token(health, 32, 128) ||
        !safe_token(gateway_secret, 32, 128)) return MOSQ_ERR_INVAL;

    struct auth_config *config = calloc(1, sizeof(*config));
    if (config == NULL) return MOSQ_ERR_NOMEM;
    config->id = id;
    config->health_password = health;
    config->gateway_password = gateway_secret;
    if (curl_global_init(CURL_GLOBAL_DEFAULT) != CURLE_OK) {
        free(config);
        return MOSQ_ERR_UNKNOWN;
    }
    char authorization[160];
    snprintf(authorization, sizeof(authorization), "Authorization: Bearer %s", token);
    config->headers = curl_slist_append(NULL, "Content-Type: application/json");
    struct curl_slist *headers = curl_slist_append(config->headers, authorization);
    OPENSSL_cleanse(authorization, sizeof(authorization));
    if (headers) config->headers = headers;
    config->http = curl_easy_init();
    if (!headers || !config->http) {
        mosquitto_plugin_cleanup(config, NULL, 0);
        return MOSQ_ERR_NOMEM;
    }
    curl_easy_setopt(config->http, CURLOPT_NOSIGNAL, 1L);
    curl_easy_setopt(config->http, CURLOPT_CONNECTTIMEOUT_MS, 250L);
    curl_easy_setopt(config->http, CURLOPT_TIMEOUT_MS, 1000L);
    curl_easy_setopt(config->http, CURLOPT_PROXY, "");
    curl_easy_setopt(config->http, CURLOPT_HTTPHEADER, config->headers);
    curl_easy_setopt(config->http, CURLOPT_WRITEFUNCTION, discard_response);

    int result = mosquitto_callback_register(id, MOSQ_EVT_BASIC_AUTH, check_password, NULL, config);
    if (result == MOSQ_ERR_SUCCESS)
        result = mosquitto_callback_register(id, MOSQ_EVT_ACL_CHECK, check_topic, NULL, config);
    if (result != MOSQ_ERR_SUCCESS) {
        mosquitto_plugin_cleanup(config, NULL, 0);
        return result;
    }
    *userdata = config;
    return MOSQ_ERR_SUCCESS;
}
