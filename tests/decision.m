#import <Foundation/Foundation.h>
#include <assert.h>

static id attr(id node, NSString *name) { return node[name]; }
static BOOL hasClass(id node, NSString *name) { return [node[@"class"] isEqual:name]; }
static BOOL visibleButton(id app, id target) { return ![target[@"hidden"] boolValue]; }
#include "../extension/decision.h"

static id group(NSString *name, NSArray *children) {
    return @{@"AXRole":@"AXGroup", @"class":name, @"AXChildren":children};
}
static id card(NSArray *children) { return group(@"group/artifact", children); }
static id chat(NSArray *cards) {
    return @{@"AXRole":@"AXWebArea", @"AXChildren":@[group(@"@container/chat-history-container", cards)]};
}
static id button(NSString *label) {
    return [@{@"AXRole":@"AXButton", @"AXTitle":label, @"AXEnabled":@YES} mutableCopy];
}
int main(void) {
    @autoreleasepool {
        id yes = button(@"Approve"), no = button(@"Decline"), alt = button(@"Use the terminal instead");
        id laptop = card(@[group(@"flex", @[yes, no, alt])]);
        assert(requestButton(nil, chat(@[laptop]), YES) == yes);
        assert(requestButton(nil, chat(@[laptop]), NO) == no);
        id once = button(@"Allow once"), deny = button(@"Deny"), session = button(@"Allow for this session");
        id tool = card(@[once,session,deny]);
        assert(requestButton(nil, chat(@[tool]), YES) == once);
        assert(requestButton(nil, chat(@[tool]), NO) == deny);
        assert(!requestButton(nil, chat(@[card(@[session,deny])]), YES));
        assert(!requestButton(nil, chat(@[laptop,tool]), YES));
        assert(!requestButton(nil, chat(@[laptop,tool]), NO));
        assert(!requestButton(nil, chat(@[card(@[yes]),card(@[no])]), YES));
        assert(!requestButton(nil, chat(@[card(@[yes,once,no])]), YES));
        assert(!requestButton(nil, chat(@[group(@"group/message-wrapper", @[laptop])]), YES));
        assert(!requestButton(nil, chat(@[chat(@[laptop])]), YES));
        assert(!requestButton(nil, chat(@[yes,no]), YES));
        assert(!requestButton(nil, chat(@[card(@[yes,no,@{@"AXRole":@"AXCheckBox", @"AXValue":@YES}])]), YES));
        yes[@"AXEnabled"] = @NO;
        assert(!requestButton(nil, chat(@[laptop]), YES));
        assert(requestButton(nil, chat(@[laptop]), NO) == no);
        no[@"hidden"] = @YES;
        assert(!requestButton(nil, chat(@[laptop]), NO));
        puts("Decision matcher passed");
    }
}
