REVIVAL_LAN_OBSERVER_VERSION = 1
REVIVAL_LAN_OBSERVER_SITE = $(BR2_EXTERNAL_REVIVAL_PATH)/../ui
REVIVAL_LAN_OBSERVER_SITE_METHOD = local
REVIVAL_LAN_OBSERVER_DEPENDENCIES = busybox jansson libxcrypt lighttpd openssl revival-telemetry util-linux zlib
ifeq ($(BR2_PACKAGE_REVIVAL_SFTP_DATA),y)
REVIVAL_LAN_OBSERVER_DEPENDENCIES += revival-sftp
endif
ifeq ($(BR2_PACKAGE_LIBCURL),y)
REVIVAL_LAN_OBSERVER_DEPENDENCIES += libcurl
endif
REVIVAL_LAN_OBSERVER_RUNTIME = $(BR2_EXTERNAL_REVIVAL_PATH)/package/revival-lan-observer

define REVIVAL_LAN_OBSERVER_USERS
	revival-observer -1 revival-observer -1 * - - - Revival LAN observer
	revival-web -1 revival-observer -1 * - - - Revival password web observer
endef

define REVIVAL_LAN_OBSERVER_INSTALL_TARGET_CMDS
	grep -qx 'CONFIG_START_STOP_DAEMON=y' $(BUSYBOX_DIR)/.config
	grep -qx 'CONFIG_FEATURE_START_STOP_DAEMON_FANCY=y' $(BUSYBOX_DIR)/.config
	grep -qx 'CONFIG_TIMEOUT=y' $(BUSYBOX_DIR)/.config
	grep -qx 'CONFIG_INSTALL=y' $(BUSYBOX_DIR)/.config
	grep -qx 'CONFIG_FLOCK=y' $(BUSYBOX_DIR)/.config
	grep -qx 'CONFIG_SETSID=y' $(BUSYBOX_DIR)/.config
	sh $(REVIVAL_LAN_OBSERVER_RUNTIME)/install-admin.sh $(TARGET_DIR) $(TARGET_CC)
endef

# The ordinary Lighttpd package installs a generic HTTP startup script.
# The opt-in observer uses its own TLS-only manual entry point.
ifeq ($(BR2_PACKAGE_REVIVAL_LAN_OBSERVER),y)
LIGHTTPD_INSTALL_INIT_SYSV =
endif

$(eval $(generic-package))
