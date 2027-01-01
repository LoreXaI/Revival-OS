include $(sort $(wildcard $(BR2_EXTERNAL_REVIVAL_PATH)/package/*/*.mk))

# The service image ships the matching smartmontools table in each ELF.
# No mutable package database or updater. Local /etc overrides remain valid.
ifeq ($(BR2_PACKAGE_REVIVAL_TELEMETRY),y)
SMARTMONTOOLS_CONF_OPTS += --without-drivedbdir
endif
