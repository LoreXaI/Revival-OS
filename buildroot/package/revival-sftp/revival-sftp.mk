REVIVAL_SFTP_VERSION = 10.6p2
REVIVAL_SFTP_SOURCE = openssh-$(REVIVAL_SFTP_VERSION).tar.gz
REVIVAL_SFTP_SITE = https://cdn.openbsd.org/pub/OpenBSD/OpenSSH/portable
REVIVAL_SFTP_LICENSE = BSD-2-Clause, BSD-3-Clause, ISC, public domain
REVIVAL_SFTP_LICENSE_FILES = LICENCE
REVIVAL_SFTP_CONF_OPTS = --without-openssl --without-zlib --without-pie --disable-security-key
REVIVAL_SFTP_MAKE_OPTS = sftp-server

ifeq ($(BR2_PACKAGE_REVIVAL_SFTP_DATA),y)
REVIVAL_SFTP_CONF_OPTS += --libexecdir=/usr/libexec \
	--with-privsep-path=/run/revival-sftp/privsep --with-privsep-user=revival-sshd
REVIVAL_SFTP_DEPENDENCIES += $(if $(BR2_PACKAGE_LIBXCRYPT),libxcrypt)
REVIVAL_SFTP_MAKE_OPTS += sshd sshd-session sshd-auth ssh-keygen
REVIVAL_SFTP_USERS = revival-sshd 456 revival-sshd 456 * - /bin/false - OpenSSH privilege separation
endif

define REVIVAL_SFTP_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0755 $(@D)/sftp-server $(TARGET_DIR)/usr/libexec/sftp-server
	$(if $(filter y,$(BR2_PACKAGE_REVIVAL_SFTP_DATA)), \
		$(INSTALL) -D -m 0755 $(@D)/sshd $(TARGET_DIR)/usr/sbin/sshd; \
		$(INSTALL) -D -m 0755 $(@D)/sshd-session $(TARGET_DIR)/usr/libexec/sshd-session; \
		$(INSTALL) -D -m 0755 $(@D)/sshd-auth $(TARGET_DIR)/usr/libexec/sshd-auth; \
		$(INSTALL) -D -m 0755 $(@D)/ssh-keygen $(TARGET_DIR)/usr/libexec/revival/sftp-keygen)
endef

$(eval $(autotools-package))
