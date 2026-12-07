REVIVAL_TELEMETRY_VERSION = 1
REVIVAL_TELEMETRY_SITE = $(BR2_EXTERNAL_REVIVAL_PATH)/../ui/phase4
REVIVAL_TELEMETRY_SITE_METHOD = local

define REVIVAL_TELEMETRY_BUILD_CMDS
	$(TARGET_CC) $(TARGET_CFLAGS) -std=c11 -Wall -Wextra -Werror \
		$(@D)/telemetry.c $(TARGET_LDFLAGS) -o $(@D)/telemetry
endef

define REVIVAL_TELEMETRY_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0755 $(@D)/telemetry $(TARGET_DIR)/usr/libexec/revival-telemetry
endef

$(eval $(generic-package))
