include $(sort $(wildcard $(BR2_EXTERNAL_REVIVAL_PATH)/package/*/*.mk))

# The service image ships the matching smartmontools table in each ELF.
# No mutable package database or updater. Local /etc overrides remain valid.
ifeq ($(BR2_PACKAGE_REVIVAL_TELEMETRY),y)
SMARTMONTOOLS_CONF_OPTS += --without-drivedbdir
endif

# Keep BUILTIN separately buildable on a fresh package tree.
ifeq ($(BR2_PACKAGE_REVIVAL_TELEMETRY),y)
ifneq ($(REVIVAL_SMART_ADAPTIVE),n)
SMARTMONTOOLS_DEPENDENCIES += nettle
SMARTMONTOOLS_CONF_ENV += LIBS="-lnettle"
define REVIVAL_ADAPTIVE_DRIVEDB
	python3 -B $(BR2_EXTERNAL_REVIVAL_PATH)/smart-profiles/prepare.py $(@D)
endef
SMARTMONTOOLS_POST_PATCH_HOOKS += REVIVAL_ADAPTIVE_DRIVEDB
endif
endif
