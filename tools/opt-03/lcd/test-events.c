/* SPDX-License-Identifier: GPL-3.0-or-later */
#include <assert.h>
#include <stdio.h>
#include <fcntl.h>
#include <sys/stat.h>
#define LCD_RUN "./monitor"
#include "lcd-events.h"
static int read_events(struct lcd_events *w)
{
	struct pollfd p = { .fd=w->fd, .events=POLLIN };
	assert(poll(&p,1,1000)==1);
	return lcd_ready(w,p.revents,1234);
}
static void put(const char *file)
{
	int fd=open(file,O_WRONLY|O_CREAT|O_TRUNC,0600);
	assert(fd>=0);
	assert(write(fd,"ok",2)==2);
	assert(close(fd)==0);
}
static int synth(struct lcd_events *w, uint32_t mask,int wd)
{
	struct inotify_event note={.wd=wd,.mask=mask};
	return lcd_changed(w,(const char*)&note,sizeof(note));
}
int main(void)
{
	struct lcd_events w={.fd=-1};
	lcd_arm(&w);
	assert(w.fd==-1 && lcd_deadline(&w,100)==400);
	assert(mkdir("./monitor",0700)==0);
	lcd_arm(&w);
	assert(w.fd==-1);
	assert(mkdir("monitor/revival-lcd",0700)==0);
	lcd_arm(&w);
	assert(w.fd>=0);
	assert(fcntl(w.fd,F_GETFD)&FD_CLOEXEC);
	assert(fcntl(w.fd,F_GETFL)&O_NONBLOCK);
	for (int k=0;k<8;k++) {
		struct timespec t;
		assert(clock_gettime(CLOCK_BOOTTIME,&t)==0);
		int64_t a=t.tv_sec*1000LL+t.tv_nsec/1000000;
		int64_t due=lcd_deadline(&w,a);
		assert(clock_gettime(CLOCK_BOOTTIME,&t)==0);
		int64_t b=t.tv_sec*1000LL+t.tv_nsec/1000000;
		assert(a<due && due<=a+1000 && ((due+999)/1000*1000-due)<=b-a);
	}
	puts("PASS missing root / missing panel / deadline / nonblocking / cloexec");
	assert(mkdir("monitor/revival-storage-health",0700)==0);
	put("monitor/revival-storage-health/status.json");
	assert(read_events(&w)==1 && w.wd[LCD_HEALTH]>=0);
	assert(chmod("monitor/revival-storage-health",0755)==0);
	assert(read_events(&w)==0);
	put("monitor/revival-storage-health/tmp");
	assert(read_events(&w)==0);
	assert(rename("monitor/revival-storage-health/tmp","monitor/revival-storage-health/status.json")==0);
	assert(read_events(&w)==1);
	put("monitor/revival-lcd/ack");
	assert(read_events(&w)==0);
	put("monitor/revival-lcd/stage");
	assert(read_events(&w)==1);
	put("monitor/unrelated");
	assert(read_events(&w)==0);
	assert(unlink("monitor/unrelated")==0);
	assert(read_events(&w)==0);
	puts("PASS late directory / pre-attach publish / publisher chmod / temp / rename / own ack / stage / unrelated");
	int bad=0;
	uint32_t badmasks[]={IN_IGNORED,IN_UNMOUNT,IN_DELETE_SELF,IN_MOVE_SELF,IN_Q_OVERFLOW};
	for (unsigned i=0;i<sizeof(badmasks)/sizeof(*badmasks);i++)
		bad+=synth(&w,badmasks[i],i==4?-1:w.wd[LCD_PANEL])<0;
	assert(bad==5);
	assert(lcd_changed(&w,"x",1)<0);
	assert(lcd_ready(&w,POLLHUP,1234)<0);
	assert(lcd_ready(&w,POLLERR,1234)<0);
	assert(lcd_ready(&w,POLLIN,1234)<0);
	assert(rename("monitor/revival-storage-health","monitor/retired")==0);
	assert(read_events(&w)<0);
	lcd_close(&w);
	assert(w.fd==-1 && lcd_deadline(&w,500)==800);
	puts("PASS synthetic overflow / lost watches / truncation / HUP / ERR / EAGAIN / retired directory / fallback");
	w=(struct lcd_events){.fd=-1};
	lcd_arm(&w);
	for(int i=1;i<=33;i++) {
		put("monitor/revival-lcd/stage");
		int result=read_events(&w);
		assert(i<=32 ? result==1 : result<0);
	}
	lcd_close(&w);
	w=(struct lcd_events){.fd=-1};
	lcd_arm(&w);
	assert(mkdir("monitor/revival-orderly-power",0700)==0);
	assert(read_events(&w)<0);
	lcd_close(&w);
	w=(struct lcd_events){.fd=-1};
	lcd_arm(&w);
	assert(w.fd>=0 && w.wd[LCD_POWER]>=0);
	put("monitor/revival-orderly-power/status");
	assert(read_events(&w)<0);
	lcd_close(&w);
	w=(struct lcd_events){.fd=-1};
	lcd_arm(&w);
	assert(w.fd==-1);
	puts("PASS overload / power directory creation / publication / startup with power status");
	return 0;
}
