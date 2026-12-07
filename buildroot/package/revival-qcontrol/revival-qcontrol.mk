REVIVAL_QCONTROL_VERSION = 0.5.7
REVIVAL_QCONTROL_SOURCE = qcontrol-$(REVIVAL_QCONTROL_VERSION).tar.xz
REVIVAL_QCONTROL_SITE = https://www.hellion.org.uk/qcontrol/releases/$(REVIVAL_QCONTROL_VERSION)
REVIVAL_QCONTROL_LICENSE = GPL-3.0+
REVIVAL_QCONTROL_LICENSE_FILES = COPYING
REVIVAL_QCONTROL_DEPENDENCIES = lua host-pkgconf

define REVIVAL_QCONTROL_BUILD_CMDS
	$(TARGET_MAKE_ENV) $(TARGET_CONFIGURE_OPTS) $(MAKE) -C $(@D) LUA_PC=lua qcontrol
endef

define REVIVAL_QCONTROL_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0755 $(@D)/qcontrol $(TARGET_DIR)/usr/sbin/qcontrol
	$(INSTALL) -D -m 0644 $(@D)/examples/ts41x.lua $(TARGET_DIR)/usr/share/qcontrol/ts41x.lua
endef

$(eval $(generic-package))
